"""HTTP GET with retries, standard library only."""

import time
import urllib.error
import urllib.request

RETRY_STATUS = {429, 500, 502, 503, 504}


def get(url: str, attempts: int = 6, wait: float = 2.0) -> bytes:
    """Return the body of `url`. Retry what may pass on its own, fail at once on the rest.

    The waits add up to 62 seconds, because Open-Meteo counts its calls per minute.
    """
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUS or attempt == attempts:
                detail = error.read()[:300].decode("utf-8", "replace")
                raise RuntimeError(f"GET {url} failed: {error.code} {detail}") from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == attempts:
                raise RuntimeError(f"GET {url} failed: {error}") from error
        time.sleep(wait * 2 ** (attempt - 1))
    raise AssertionError("unreachable")
