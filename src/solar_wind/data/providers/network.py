"""Сетевые настройки для совместимости с локальными SOCKS-прокси."""

from __future__ import annotations

import os


_PROXY_VARIABLES = (
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
    "http_proxy", "https_proxy", "all_proxy",
)


def normalize_proxy_environment() -> None:
    """Нормализует распространённую запись socks:// до схемы HTTPX socks5://.

    Некоторые клиенты (в частности, Nekoray) экспортируют ALL_PROXY как
    socks://host:port. HTTPX ожидает socks5:// или socks5h://.
    """
    for name in _PROXY_VARIABLES:
        value = os.environ.get(name)
        if value and value.lower().startswith("socks://"):
            os.environ[name] = "socks5://" + value[len("socks://"):]


def get_json_with_retry(client, url: str, *, attempts: int = 2, retry_delay: float = 0.2):
    """GET JSON with bounded retries for transient transport and server failures.

    Client-side errors and invalid JSON are returned immediately: retrying them
    would hide contract errors and waste requests.
    """
    import time

    import httpx

    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    for attempt in range(attempts):
        delay = min(max(retry_delay, 0.0) * (2 ** attempt), 1.0)
        try:
            response = client.get(url)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            transient = exc.response.status_code == 429 or exc.response.status_code >= 500
            if not transient or attempt + 1 >= attempts:
                raise
            retry_after = exc.response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = min(max(float(retry_after), 0.0), 5.0)
                except ValueError:
                    pass
        except httpx.TransportError:
            if attempt + 1 >= attempts:
                raise
        if delay > 0:
            time.sleep(delay)
