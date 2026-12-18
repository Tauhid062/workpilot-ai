"""A small JSON-over-HTTPS client built on urllib, so no extra SDKs are needed.
Tests replace `send` to avoid the network."""
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)
TIMEOUT = 15


class ProviderError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def send(method, url, *, headers=None, json_body=None, form=None, timeout=TIMEOUT):
    """Returns (status, parsed_json_or_text, response_headers)."""
    # Only web URLs: urllib would otherwise also open file:// and other schemes.
    if urllib.parse.urlsplit(url).scheme not in ("https", "http"):
        raise ProviderError("Refused a request to a non-web address.")
    data = None
    headers = dict(headers or {})
    headers.setdefault("User-Agent", "WorkPilot-AI")
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
            raw, status, rh = resp.read(), resp.status, dict(resp.headers)
    except urllib.error.HTTPError as exc:
        raw, status, rh = exc.read(), exc.code, dict(exc.headers or {})
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        log.warning("request to %s failed: %s", urllib.parse.urlsplit(url).netloc, exc)
        raise ProviderError("Couldn't reach the service. Try again in a moment.") from exc
    text = raw.decode("utf-8", "replace")
    try:
        body = json.loads(text) if text else None
    except ValueError:
        body = text
    return status, body, rh


def request(method, url, **kw):
    status, body, headers = send(method, url, **kw)
    if status >= 400:
        message = None
        if isinstance(body, dict):
            err = body.get("error")
            message = body.get("message") or (err.get("message") if isinstance(err, dict) else None)
        raise ProviderError(message or f"The service answered with an error ({status}).", status=status)
    return body, headers
