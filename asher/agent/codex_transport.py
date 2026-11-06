"""Bounded official CLI JSONL transport. No shell and no raw provider logs."""
import json
import os
import queue
import subprocess
import threading
import time


def cli_environment():
    # Saved CLI authentication remains owned by Codex. Never read/copy its tokens.
    allowed = {'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATH', 'PATHEXT', 'COMSPEC',
               'SYSTEMDRIVE', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'HOME', 'HOMEDRIVE', 'HOMEPATH'}
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def run_jsonl(argv, prompt, cwd, token, seconds, on_event):
    token.raise_if_cancelled()
    process = subprocess.Popen(tuple(argv), cwd=cwd, env=cli_environment(), shell=False,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    messages = queue.Queue(maxsize=64)
    stop = threading.Event()
    def kill(*_):
        if process.poll() is None:
            process.kill()
    def put(value):
        while not stop.is_set():
            try:
                messages.put(value, timeout=.05)
                return
            except queue.Full:
                pass
    def drain():
        try:
            total = 0
            while line := process.stdout.readline(65537):
                total += len(line)
                if len(line) > 65536 or total > 1048576:
                    put(('error', 'Provider output budget exceeded'))
                    return
                put(('line', line))
        except (OSError, ValueError):
            put(('error', 'Provider output unavailable'))
        finally:
            put(('end', None))
    def feed():
        try:
            process.stdin.write(prompt.encode('utf-8'))
            process.stdin.close()
        except (OSError, ValueError):
            pass
    reader = threading.Thread(target=drain, daemon=True)
    writer = threading.Thread(target=feed, daemon=True)
    unlink = token.add_callback(kill)
    reader.start()
    writer.start()
    deadline = time.monotonic() + seconds
    count = 0
    try:
        while True:
            token.raise_if_cancelled()
            if time.monotonic() >= deadline:
                raise ValueError('Provider deadline exceeded')
            try:
                kind, value = messages.get(timeout=.05)
            except queue.Empty:
                continue
            if kind == 'end':
                break
            if kind == 'error':
                raise ValueError(value)
            count += 1
            if count > 512:
                raise ValueError('Provider event budget exceeded')
            try:
                event = json.loads(value)
                if not isinstance(event, dict):
                    raise ValueError()
            except (ValueError, UnicodeError):
                raise ValueError('Malformed provider event') from None
            on_event(event)
        token.raise_if_cancelled()
        return process.wait(timeout=max(.01, deadline - time.monotonic()))
    finally:
        unlink()
        stop.set()
        kill()
        process.wait(timeout=2)
        reader.join(1)
        writer.join(1)
        if not reader.is_alive():
            process.stdout.close()
        if not writer.is_alive():
            process.stdin.close()
