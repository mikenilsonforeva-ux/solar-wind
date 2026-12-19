# Оперативные данные NOAA SWPC

Этап 2 получает публичные JSON-продукты NOAA SWPC без API-ключа.

| Показатель | Endpoint | Поля |
|---|---|---|
| Межпланетное магнитное поле | `/json/rtsw/rtsw_mag_1m.json` | `bt`, `bz_gsm`, `time_tag`, `source`, `active` |
| Плазма солнечного ветра | `/json/rtsw/rtsw_wind_1m.json` | `proton_speed`, `proton_density`, `proton_temperature` |
| Планетарный Kp | `/products/noaa-planetary-k-index.json` | `Kp`, `time_tag` |
| Рентгеновский поток GOES | `/json/goes/primary/xrays-1-day.json` | `flux`, `time_tag`, `satellite` |

Полные URL начинаются с `https://services.swpc.noaa.gov`.

## Важные замечания

- Для магнитного поля и плазмы учитывается строка с `active=true`, если такая строка присутствует. Это выбор первичного источника SWPC, а не оценка качества других аппаратов.
- Для Kp и GOES используется наиболее поздняя временная метка.
- Класс рентгеновского события в интерфейсе оценивается по текущему потоку диапазона 0,1–0,8 нм. Это не подмена официального каталога вспышек и не обязательно окончательный peak-класс события.
- Временные метки источника показываются отдельно от времени получения ответа.
- Если один endpoint недоступен, остальные показатели продолжают отображаться.
- NOAA предупреждает о возможных перебоях в потоках in-situ; значения не следует трактовать как гарантированно непрерывные.

Источники:
- https://www.swpc.noaa.gov/products/solar-wind
- https://www.spaceweather.gov/products/planetary-k-index
- https://www.weather.gov/media/notification/pdf_2026/scn26-21_Data_Format_Changes_Impacting_SWPC_Products.pdf
