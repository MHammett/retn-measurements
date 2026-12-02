"""Shared helpers for the RETN measurement baseline scripts.

Rules baked in: identify ourselves with a User-Agent, cache reads, back off on 429, and
STOP (raise Blocked) on 403 or a 429 that persists. No CAPTCHA or rate-limit workarounds.
"""
import gzip, hashlib, io, ipaddress, json, os, sys, time, urllib.error, urllib.request

UA = "research-retn-baseline/1.0 (public-data research; contact via repo MHammett/retn-measurements)"
HERE = os.path.dirname(os.path.abspath(__file__))
CARRIERS = json.load(open(os.path.join(HERE, "carriers.json")))


class Blocked(RuntimeError):
    """A server refused us (403) or kept rate-limiting (429). Stop and report; do not work around."""


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def http(url, *, headers=None, data=None, method=None, timeout=90, retries=4, min_gap=0.0, _last=[0.0]):
    """GET/POST returning (status, headers, body bytes). Backs off on 429/5xx; raises Blocked on 403/persistent 429."""
    h = {"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "identity"}
    h.update(headers or {})
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    delay = 5.0
    for attempt in range(retries + 1):
        gap = min_gap - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        _last[0] = time.time()
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            body = e.read()
            if e.code == 403:
                raise Blocked(f"403 from {url}: {body[:200]!r}")
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                wait = float(ra) if ra and ra.replace(".", "").isdigit() else delay
                if attempt == retries or wait > 900:
                    raise Blocked(f"429 from {url} persisted (Retry-After={ra})")
                log(f"429 from {url}; waiting {wait:.0f}s")
                time.sleep(wait); delay *= 2; continue
            if e.code >= 500 and attempt < retries:
                time.sleep(delay); delay *= 2; continue
            return e.code, dict(e.headers), body
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == retries:
                raise
            time.sleep(delay); delay *= 2
    raise RuntimeError("unreachable")


def get_json(url, **kw):
    st, hd, body = http(url, **kw)
    if st != 200:
        raise RuntimeError(f"{st} from {url}: {body[:200]!r}")
    return json.loads(body)


class Cache:
    """Tiny on-disk JSON cache keyed by URL hash."""
    def __init__(self, root):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def path(self, key):
        return os.path.join(self.root, hashlib.sha1(key.encode()).hexdigest() + ".json")

    def get(self, key, fetch, max_age=None):
        p = self.path(key)
        if os.path.exists(p) and (max_age is None or time.time() - os.path.getmtime(p) < max_age):
            return json.load(open(p))
        v = fetch()
        json.dump(v, open(p, "w"))
        return v


def save_json(path, obj, gz=False, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    s = json.dumps(obj, indent=indent, sort_keys=False)
    if gz:
        with gzip.open(path + ".gz", "wt", encoding="utf-8") as f:
            f.write(s)
    else:
        with open(path, "w") as f:
            f.write(s)


def is_public_ip(a):
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return False
    return ip.is_global and not ip.is_multicast
