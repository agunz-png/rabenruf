"""Bounded retries for read-only HTTP requests used by optional Herold checks."""
import http.client
import json
import time
import urllib.error
import urllib.request

TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)


class TransientReadError(RuntimeError):
    """A read failed after the retry budget; do not treat it as empty data."""


def read_json_retry(request, *, timeout=25, label="Herold API", attempts=3):
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in TRANSIENT_HTTP:
                raise
            reason = f"HTTP {error.code}"
        except NETWORK_ERRORS as error:
            reason = type(error).__name__
        if attempt < attempts:
            print(f"{label}: {reason}; retry {attempt + 1}/{attempts}.")
            time.sleep(2 ** attempt)
        else:
            raise TransientReadError(f"{label}: {reason} after {attempts} attempts")
