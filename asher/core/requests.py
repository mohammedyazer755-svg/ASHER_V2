"""Request identity and cancellation across workers, providers, and playback."""
from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, replace, is_dataclass
from functools import wraps
import threading
import subprocess
import time
from typing import Callable, Any
from uuid import uuid4, UUID
from .cancellation import CancellationToken, CancelledError


@dataclass(frozen=True)
class RequestContext:
    request_id: str
    cancellation: CancellationToken


_current = ContextVar('asher_request', default=None)


def current_request() -> RequestContext | None:
    return _current.get()


def current_request_id() -> str:
    context = current_request()
    return context.request_id if context else ''


@contextmanager
def request_scope(context: RequestContext):
    binding = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(binding)


def check_request() -> None:
    context = current_request()
    if context:
        context.cancellation.raise_if_cancelled()


class RequestBusyError(RuntimeError):
    pass


class RequestManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active: RequestContext | None = None
        self.latest: RequestContext | None = None

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active is not None and not self._active.cancellation.cancelled

    def begin(self, request_id: str | None = None) -> RequestContext:
        with self._lock:
            if self.busy:
                raise RequestBusyError('A request is already in progress')
            context = current_request()
            if context is None:
                identity = str(UUID(str(request_id))) if request_id else str(uuid4())
                if UUID(identity).version != 4:
                    raise ValueError("Request identity must be a UUID4")
                context = RequestContext(identity, CancellationToken())
            context.cancellation.raise_if_cancelled()
            if self.latest is not None and self.latest is not context:
                self.latest.cancellation.cancel("Superseded by a new request")
            self._active = self.latest = context
            return context

    def finish(self, context: RequestContext) -> None:
        with self._lock:
            if self._active is context:
                self._active = None

    def cancel(self) -> RequestContext | None:
        with self._lock:
            context = self.latest
            if context:
                context.cancellation.cancel('Cancelled by user')
            return context

    @contextmanager
    def guard(self):
        with self._lock:
            check_request()
            yield


def traced_request(function):
    """Reserve before work and reject results from cancelled request workers."""
    @wraps(function)
    def run(self, *args, **kwargs):
        request_id = kwargs.pop('request_id', None)
        context = self._requests.begin(request_id)
        try:
            with request_scope(context):
                result = function(self, *args, **kwargs)
                check_request()
                if is_dataclass(result) and hasattr(result, 'request_id'):
                    result = replace(result, request_id=context.request_id)
                return result
        finally:
            self._requests.finish(context)
    return run


def traced_result(function):
    @wraps(function)
    def run(*args, **kwargs):
        check_request()
        result = function(*args, **kwargs)
        check_request()
        if is_dataclass(result) and hasattr(result, 'request_id'):
            result = replace(result, request_id=current_request_id() or result.request_id)
        return result
    return run


def cancellable_call(function: Callable[[], Any], token: CancellationToken | None = None):
    """Wait responsively; an uncooperative provider cannot publish late results.

    Providers register transport close hooks when a response becomes available.
    A connection still being established remains bounded by its network timeout.
    """
    context = current_request()
    token = token or (context.cancellation if context else None)
    if token is None:
        return function()
    token.raise_if_cancelled()
    ready = threading.Event()
    output = []
    inherited = copy_context()
    def work():
        try:
            output.append((True, inherited.run(function)))
        except BaseException as error:
            output.append((False, error))
        finally:
            ready.set()
    threading.Thread(target=work, name='asher-request-io', daemon=True).start()
    while not ready.wait(.02):
        token.raise_if_cancelled()
    token.raise_if_cancelled()
    success, result = output[0]
    if not success:
        raise result
    return result


def close_on_cancel(resource):
    """Close transport off the stop caller's thread, avoiding socket lock waits."""
    context = current_request()
    close = getattr(resource, 'close', None)
    if not context or not callable(close):
        return lambda: None
    def close_safely():
        try:
            close()
        except Exception:
            pass
    def abort(reason):
        threading.Thread(target=close_safely, name='asher-transport-close', daemon=True).start()
    return context.cancellation.add_callback(abort)


def traced_continuation(function):
    """Keep the original request identity while approving a paused plan."""
    @wraps(function)
    def run(self, *args, **kwargs):
        active = self.loop.active
        if active is None:
            return function(self, *args, **kwargs)
        latest = self._requests.latest
        context = latest if latest and latest.request_id == active.plan.request_id else RequestContext(active.plan.request_id or str(uuid4()), active.token)
        with request_scope(context):
            return traced_request(function)(self, *args, **kwargs)
    return run


def cancel_owned_process(process, token: CancellationToken):
    """Cancel only this request's still-running child; bound graceful shutdown."""
    def kill_if_running():
        try:
            if process.poll() is None:
                process.kill()
        except OSError:
            pass
    def terminate(reason):
        try:
            if process.poll() is None:
                process.terminate()
                timer = threading.Timer(.25, kill_if_running)
                timer.daemon = True
                timer.start()
        except OSError:
            pass
    return token.add_callback(terminate)


def run_request_process(command, *, timeout: float, **kwargs):
    """Run fixed inventory commands with ownership scoped to the request."""
    context = current_request()
    if context is None:
        return subprocess.run(command, timeout=timeout, **kwargs)
    check_request()
    kwargs = dict(kwargs)
    check = kwargs.pop('check', False)
    if kwargs.pop('capture_output', False):
        kwargs['stdout'] = subprocess.PIPE
        kwargs['stderr'] = subprocess.PIPE
    process = subprocess.Popen(command, **kwargs)
    unlink = cancel_owned_process(process, context.cancellation)
    deadline = time.monotonic() + timeout
    try:
        while True:
            check_request()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                process.kill()
                process.communicate()
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                stdout, stderr = process.communicate(timeout=min(.025, remaining))
                check_request()
                result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                if check:
                    result.check_returncode()
                return result
            except subprocess.TimeoutExpired:
                continue
    finally:
        unlink()
        if context.cancellation.cancelled:
            def reap():
                try:
                    process.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                finally:
                    for pipe in (process.stdout, process.stderr):
                        if pipe:
                            pipe.close()
            threading.Thread(target=reap, name='asher-process-cleanup', daemon=True).start()
