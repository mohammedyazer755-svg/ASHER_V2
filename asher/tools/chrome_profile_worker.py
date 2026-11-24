"""Read only a native Chrome avatar. No network, page DOM or control actions."""
import json
import sys
from asher.tools.chrome import _native_avatar_matches

if __name__=='__main__':
    try:
        data=json.loads(sys.stdin.buffer.read(2049))
        if type(data['handle']) is not int or data['handle']<=0 or not isinstance(data['name'],str) or len(data['name'])>160:
            raise ValueError()
        result=_native_avatar_matches(data['handle'],data['name'],data['executable'])
    except Exception:result=False
    sys.stdout.write(json.dumps({'observed':result is True}))
