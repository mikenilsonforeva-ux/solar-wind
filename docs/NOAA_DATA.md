# Оперативные данные NOAA SWPC

Этап 2 использует публичные JSON-продукты NOAA SWPC без API-ключа.

| Показатель | Endpoint | Основные поля |
|---|---|---|
| Межпланетное магнитное поле | `/json/rtsw/rtsw_mag_1m.json` | `bt`, `bz_gsm`, `time_tag`, `source`, `active` |
| Плазма солнечного ветра | `/json/rtsw/rtsw_wind_1m.json` | `proton_speed`, `proton_density`, `proton_temperature` |
| Планетарный Kp | `/products/noaa-planetary-k-index.json` | `Kp`, `time_tag` |
| Рентгеновский поток GOES | `/json/goes/primary/xrays-1-day.json` | `flux`, `energy`, `time_tag`, `satellite` |
| Каталог вспышек GOES | `/json/goes/primary/xray-flares-7-day.json` | `begin_time`, `max_time`, `end_time`, `max_class`, `max_xrlong`, `satellite` |

Полные URL начинаются с `https://services.swpc.noaa.gov`.

## Интерпретация

- Для магнитного поля и плазмы учитывается строка с `active=true`, если такая строка присутствует.
- Для Kp и GOES используется наиболее поздняя временная метка.
- Текущий рентгеновский поток — измерение; каталог вспышек — отдельные распознанные события с пиковым классом.
- Класс события берётся из поля `max_class`, а не пересчитывается из мгновенного потока.
- Все временные метки каталога отображаются в UTC.
- Если один endpoint недоступен, остальные ответы продолжают обрабатываться независимо.

Источники:
- https://services.swpc.noaa.gov/json/goes/primary/
- https://www.spaceweather.gov/products/goes-x-ray-flux
- https://docs.sunpy.org/en/latest/generated/gallery/time_series/goes_xrs_nrt_data.html
- https://www.swpc.noaa.gov/products/solar-wind
- https://www.spaceweather.gov/products/planetary-k-index
