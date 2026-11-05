"""Private JSON worker entry point; no shell/action strings or arbitrary code."""
import json
import sys

from asher.tools.uia import UIAEngine, UIAError, UIAProfile


def main():
    try:
        from asher.tools.uia_native import NativeUIA
        raw = sys.stdin.read(32769)
        if len(raw) > 32768:
            raise UIAError('unsupported')
        request = json.loads(raw)
        profile = UIAProfile(**request['profile'])
        result = UIAEngine(NativeUIA()).execute(request['operation'], profile,
                                               request['arguments'], request.get('expected'))
    except UIAError as error:
        result = {'error': error.code}
    except ImportError:
        result = {'error': 'unsupported'}
    except Exception:
        # Provider errors may contain private UI text; never emit repr/tracebacks.
        result = {'error': 'worker_failed'}
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
