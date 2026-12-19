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
