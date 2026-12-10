"""Small, bounded HTTP and frame-identity contract. No implicit credentials or redirects."""
import hashlib
import json
import math
import re
import urllib.error
import urllib.request
import uuid

CHANNEL = 'bm-frame-probe-v1'
PREFIX = '/api/bm-frame/v1'
MODEL = 'qwen3-vl-embedding-2b-int8'
PROMPT = 'Represent this image.'
DIMS = 2048
MAX_FRAME = 12 * 1024 * 1024
SHA = re.compile(r'[0-9a-f]{64}\Z')


class Fault(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status
        super().__init__(code)


def require(condition, code, status=400):
    if not condition:
        raise Fault(code, status)


def ident(value):
    try:
        ok = str(uuid.UUID(value)) == value
    except (ValueError, AttributeError, TypeError):
        ok = False
    require(ok, 'invalid_uuid')
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


# Direct TLS with system trust; no browser cookies, proxy credentials, auto-redirect or .netrc.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def http(url, headers=None, data=None, limit=2**20, timeout=35):
    try:
        q = urllib.request.Request(url, headers=headers or {}, data=data)
        with _opener.open(q, timeout=timeout) as r:
            raw = r.read(limit + 1)
            require(len(raw) <= limit, 'response_too_large', 502)
            return r.status, raw
    except urllib.error.HTTPError as e:
        # Do not log the body, tokens, redirects or raw inputs.
        return e.code, e.read(min(limit, 65536))
    except (OSError, ValueError) as e:
        raise Fault('network_or_tls_error', 503) from e


def api_json(url, headers=None, data=None, timeout=35):
    st, raw = http(url, headers, data, timeout=timeout)
    require(st == 200, 'http_' + str(st), st if st in (401,403,404,409,429) else 502)
    try:
        doc = json.loads(raw)
    except ValueError as e:
        raise Fault('expected_json', 502) from e
    require(isinstance(doc, dict) and doc.get('success') is not False, 'api_rejected', 502)
    return doc


def frame_label(kb_name, frame, total):
    return f'{kb_name}白膜参考{frame:0{max(2,len(str(total-1)))}d}'


def valid_vector(v):
    return (isinstance(v, list) and len(v) == DIMS
            and all(type(x) in (int,float) and math.isfinite(x) and abs(x) < 1e10 for x in v)
            and math.fsum(x*x for x in v) > 1e-12)


def cosine(a,b):
    require(valid_vector(a) and valid_vector(b), 'malformed_vector', 409)
    return math.fsum(x*y for x,y in zip(a,b)) / math.sqrt(math.fsum(x*x for x in a)*math.fsum(x*x for x in b))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()
