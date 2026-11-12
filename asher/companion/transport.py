"""One-request TLS adapter, deliberately without bind/listen/discovery/autostart.

The embedding host owns certificate provisioning, a bounded accept loop and
owner-approved network exposure. Plain sockets and TLS <1.3 are rejected.
"""
import json
import ssl
import struct
import time

from asher.companion.service import strict_json

MAX_PACKET = 16384


def _read_exact(stream, size, deadline=None):
    result = bytearray()
    while len(result) < size:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0: raise TimeoutError('Companion packet deadline exceeded')
            stream.settimeout(remaining)
        data = stream.recv(size - len(result))
        if not data: raise ValueError('Truncated companion packet')
        result.extend(data)
    return bytes(result)


def read_packet(stream, *, deadline=None):
    size = struct.unpack('>I', _read_exact(stream, 4, deadline))[0]
    if not 0 < size <= MAX_PACKET: raise ValueError('Companion packet too large')
    return strict_json(_read_exact(stream, size, deadline).decode('utf-8'))


def write_packet(stream, packet):
    raw = json.dumps(packet, separators=(',',':'), allow_nan=False).encode('utf-8')
    if not 0 < len(raw) <= MAX_PACKET: raise ValueError('Companion packet too large')
    stream.sendall(struct.pack('>I', len(raw)) + raw)


def serve_one(stream, service):
    if not isinstance(stream, ssl.SSLSocket) or stream.version() != 'TLSv1.3':
        raise PermissionError('A verified TLS 1.3 connection is required')
    stream.settimeout(3)
    # One encrypted v2 frame per connection. Pairing invitations/requests are
    # exchanged out of band through trusted local interfaces in this slice.
    frame = read_packet(stream, deadline=time.monotonic() + 3)
    write_packet(stream, service.exchange(frame.get('sid'), frame))
