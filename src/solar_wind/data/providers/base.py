"""Базовый асинхронный HTTP-клиент для провайдеров."""

from __future__ import annotations

from typing import Any

import httpx


class ProviderError(RuntimeError):
    """Ошибка получения или разбора данных внешнего источника."""


class HttpProvider:
    def __init__(self, base_url: str, *, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            headers={"User-Agent": "SolarWind/0.1 (+https://github.com/mikenilsonforeva-ux/solar-wind)"},
        )

    async def get_json(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        try:
            response = await self._client.get(path, params=params)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Не удалось получить данные {self.base_url}{path}: {exc}") from exc

    async def close(self) -> None:
        await self._client.aclose()
