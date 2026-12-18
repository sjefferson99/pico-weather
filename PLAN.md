# Pico Weather - Plan

Working notes from the December 2026 code review. Goal: get the station feeding Home Assistant as soon as possible, then add wind and rain.

## Current setup

- Pico 2 W, standard MicroPython firmware.
- BME280 at `0x76` on I2C0 (SDA GP0, SCL GP1). BME688 available but not wired.
- Wind and rain sensors are mounted, connected via RJ11. Not wired to the Pico yet.
- Board is on the IoT WiFi. Firewall rules from the station to HA are needed/planned.

## Code structure

```
main.py -> WeatherStation (lib/weather.py)
  BME280 (lib/bme280.py -> lib/drivers/bme280.py)   polls, calls WeatherData.add_readings()
  WirelessNetwork (lib/networking.py)                monitor task: reconnect + NTP sync
  WeatherData (lib/weather_data.py)                  per-destination upload queue + file cache
    destinations/: Destination base, InfluxDB, Example
    async_request.py -> uaiohttpclient.py (HTTP/1.0, http, or https with a CA file)
```

It is not a state machine. There are 4 asyncio tasks: network monitor, BME280 poll, data watcher (an `Event` triggers the uploads) and cached data manager (retries every `UPLOAD_RETRY_SECONDS`).

## Done (PRs #12-#14)

- Networking replaced with the pico-clock version:
  - reconnects when WiFi drops
  - NTP failure no longer sets the RTC to 2000
  - NTP only scheduled once the network is ready
  - WiFi password no longer logged
  - SMIBHID `error_handling.py` removed
- BME280: pure `machine.I2C` driver, forced mode (fresh reading each time), async reads.
- `/data/weather_data_cache.txt` created at startup, so the cache manager no longer crashes with ENOENT.

## Done (PRs #15-#17)

- Weather data (#15): the cache is written and read as JSON lines so it can be replayed; readings added during an upload are kept; the cache is capped at `CACHE_MAX_ENTRIES`; only the destinations in `DESTINATIONS` are built; `cache_on_failure` flag per destination; sensor polls wait for the first time sync; duplicate constants and settings tidied.
- Network watchdog (#16): watchdog, Wi-Fi chip power cycle, post-DHCP settle delay, NTP fallback IP.
- HTTP (#17): sockets closed after every request; `HTTP_TIMEOUT_SECONDS` timeout; request headers kept on redirects; https via a root CA in `HTTPS_CA_CERT_FILE` (README covers setup, errors and the LAN https proxy alternative); status checked before parsing JSON. The https path has not been tested on hardware yet.

## Done (PR #18)

- `sea_level_pressure` rounded to 2 dp; `utils.py` uses `asyncio` rather than `uasyncio`; `__pycache__/` ignored.

## Done (HA web server)

- Microdot 2.8.0 copied into `lib/microdot/`. `lib/web_server.py` serves `GET /api/readings` (latest merged readings, `timestamp`, `age_seconds`, 503 before the first reading) and `GET /api/status`. HA polls with the RESTful integration at `scan_interval: 30`. API and HA YAML are in the README.
- `WeatherData` keeps the latest readings, whatever `DESTINATIONS` is set to. New config keys: `WEB_SERVER_ENABLED`, `WEB_SERVER_PORT`.
- To check on hardware: the server binds before Wi-Fi connects and keeps serving after a reconnect; RAM after importing microdot (precompile with `mpy-cross` if tight).

## To do: features

### Home Assistant: MQTT (optional)
- `mqtt_as` (async, reconnects) plus HA MQTT discovery as a new `Destination`, if push is ever preferred over the HTTP pull. Independent of the web server.
- Wunderground pull into HA is not recommended (cloud dependency, latency, rate limits).
- Later: a static swagger-style API page served by microdot, like smibhid's.

### Wind (issue #3)
- Start a new branch from `main`. Do not build on `3-add-wind-speed-gust-speed-and-direction-to-data-readings`: it is behind main and its `lib/sensors/wind.py` (threaded) has several bugs:
  - `average_wind` is undefined in the normal path
  - `start` is used before it's assigned
  - `ticks_ms()` subtraction without `ticks_diff` (wraps after ~12 days)
  - off-by-one errors in the averages and the gust window
  - logs to file from core 1
- Branch `3-wind-speed-gust-direction` (from `main`, linked to #3). One PR, drafted one commit per conversation and left uncommitted for review; this section is the brief. Each commit leaves the board running.
- **Standard** (Met Office, WMO CIMO Guide ch. 5): speed sampled every 0.25 s; gust = highest 3 s mean (last 12 samples, overlapping, every 0.25 s); mean speed and direction over the 10 min before the report; direction sampled every 1 s and averaged so the 0/360 wrap works; calm (mean < 0.2 m/s) reported as direction 0, north as 360; direction from true north, where the wind blows from.
- **Anemometer debounce:** a hard `machine.Timer` IRQ samples the pin every 1 ms; the level only changes after `WIND_DEBOUNCE_MS` samples in a row disagree with it, and open -> closed is a closure. An edge IRQ was tried first and dropped: a jumper test gave hundreds of edges per touch about 30 us apart (an IRQ storm), gaps over 1 ms inside the bounce, and the pin read in the handler did not show the edge's direction, so releases were counted. The handler must not allocate (small ints only). The Enviro 958.8 m/s spikes were contact bounce: ticks like `[12711, 12711, 12712]`. Max countable rate about 1000 / (2 * 3) = 166 closures/s.
- **Sampler:** an async task every 0.25 s takes the closures since the last run and the measured `ticks_diff` time, so loop jitter doesn't skew the result. A 12-slot running sum gives the 3 s gust; keep the highest since the last report (and, from commit 6, the vane's mean direction over those 3 s). Every 1 s it reads the vane into the current minute's sin/cos sums. Every 60 s it closes the minute into a 10-entry ring (closures, time, sin, cos, gust, gust direction) and reports. No `_thread`.
- **Reporting:** `weather_data.add_readings()` every `WIND_REPORT_SECONDS`, on a fixed schedule (`async_sleep_until_next` in `lib/utils.py`, also used by the BME280 poll) so a busy loop doesn't make the reports drift. Sampling starts at boot; reporting starts from `WeatherStation.async_start_sensor_polls`, after the first time sync, like the BME280. Round speeds to 2 dp and directions to 1 dp. Until 10 min have passed, the means use what is there.
- **Readings:** `wind_speed`, `wind_direction` (10 min mean); `wind_speed_2m`, `wind_direction_2m` (2 min mean, for Wunderground); `wind_gust`, `wind_gust_direction` (last 60 s); `wind_gust_10m`, `wind_gust_direction_10m`.
- **Speed:** m/s = closures per second * `WIND_MS_PER_HZ`. Default 0.959, from Enviro v0.2.0 (`2*pi*7.0*0.0218`, counting both edges / 2). Enviro issue #176 (open, unconfirmed) suggests 2x too high; the datasheet says 2.4 km/h per closure/s = 0.667. Check against a reference anemometer or a nearby Met Office station.
- **Direction:** `machine.ADC`, volts = `read_u16() * 3.3 / 65535`. Nearest match in `ADC_TO_DEGREES`, where index * 22.5 = degrees: `(2.533, 1.308, 1.487, 0.270, 0.300, 0.212, 0.595, 0.408, 0.926, 0.789, 2.031, 1.932, 3.046, 2.667, 2.859, 2.265)` (Enviro). Then `(deg + WIND_DIRECTION_OFFSET) % 360`, and a result of 0 becomes 360. Raw volts logged at info for recalibration.
- **Wiring** (Enviro schematic, RJ11 port B): B2 vane to the ADC pin with a 10k resistor from 3V3 to that pin; B3 anemometer to a digital pin with the internal pull-up; B4 GND. Avoid GP0/1 (I2C), GP23-25 and GP29 (Pico W); GP10 is kept for rain.
- **Config** (added in the commit that first uses each key, in a `## Wind` section after the BME280 one): `WIND_SPEED_PIN = 9`, `WIND_DEBOUNCE_MS = 3`, `WIND_ENABLED = True`, `WIND_MS_PER_HZ = 0.959`, `WIND_REPORT_SECONDS = 60`, `WIND_MEAN_MINUTES = 10`, `WIND_DIRECTION_PIN = 26` (ADC only on GP26-28), `WIND_DIRECTION_OFFSET = 0`, `WIND_CALM_MS = 0.2`. Update the board's `config.py` too.
- **Commits** (tick off as they land):
  1. [x] **Anemometer pulse counting** (`8cf16c9`): `WIND_SPEED_PIN`, `WIND_DEBOUNCE_MS`; `lib/wind.py` `Wind` class with the 1 ms timer debounce and `closures` count (wraps at 30 bits to stay a small int; read it with `closures_since(count, previous)`). Not started by the station yet. Check: `from lib.wind import Wind; w = Wind()`, spin the cups, read `w.closures`.
  2. [ ] **Speed and gust, reported:** `WIND_ENABLED`, `WIND_MS_PER_HZ`, `WIND_REPORT_SECONDS`; 0.25 s sampler, 3 s gust; every 60 s reports `wind_speed` (60 s mean for now) and `wind_gust`; created and started by `WeatherStation` when `WIND_ENABLED`. Check: readings in `/api/readings`.
  3. [ ] **Rolling means:** `WIND_MEAN_MINUTES`; 10-entry minute ring; `wind_speed` becomes the 10 min mean; adds `wind_speed_2m` and `wind_gust_10m`.
  4. [ ] **Vane reading:** `WIND_DIRECTION_PIN`, `WIND_DIRECTION_OFFSET`; ADC volts, nearest `ADC_TO_DEGREES` match, offset, raw volts logged. Not reported yet. Check: turn the vane through the 8 main points at the REPL.
  5. [ ] **Direction averaging:** `WIND_CALM_MS`; 1 s vane samples into per-minute sin/cos sums; reports `wind_direction` and `wind_direction_2m`; 0 when calm, north is 360.
  6. [ ] **Gust direction:** mean vane direction over the gust's 3 s; reports `wind_gust_direction` and `wind_gust_direction_10m`.
  7. [ ] **README:** readings in the `/api/readings` example, HA YAML for the wind sensors (`device_class: wind_speed`, direction with `state_class: measurement_angle`).
- [x] **Wiring docs** (`7f90aa6`): `docs/images/wiring.svg` and README `## Wiring` (BME280, RJ11 pinout, R1, rain to GND). Images and other docs go in `docs/`.
- Delete the old `3-add-wind-...` branch once this merges.

### Rain
- Pin IRQ per bucket tip, `RAIN_MM_PER_TICK = 0.2794`.
- Wiring: on Enviro (RJ11 port A) the switch connects A4 to V+ (A3), with a pull-down. The RP2350's internal pull-down is unreliable (erratum E9), so wire the switch to GND instead and use the internal pull-up, like the anemometer.
- `rain_per_hour` as a rolling hour.
- `rain_today` resets at local midnight. Use `utimezone` from pico-clock (`Europe/London`) instead of the hard-coded BST table.

### Wunderground destination
- Port `lib/wunderground.py` (wind branch) as a `Destination` subclass. It is currently sync `urequests`, with undefined `config`/`logging` names.
- Conversions are in `lib/helpers_old.py` on the wind branch: C->F, hPa->inHg, m/s->mph, mm->in, dewpoint. Move the ones needed into `lib/helpers.py`.
- Cached readings need the real `dateutc`; live readings can send `now`.
- Upload direct from the Pico; no proxy needed. Every derived value is cheap on the Pico: wind averages and gusts come from the wind module; `dailyrainin` and `rainin` from the rain module (#4); `dewptf` from the BME280 readings; unit conversions in `helpers.py`. Mapping: `winddir`/`windspeedmph` <- 2 min mean, `windspdmph_avg2m`/`winddir_avg2m`, `windgustmph`/`windgustdir` <- 60 s gust, `windgustmph_10m`/`windgustdir_10m`.
- Wunderground wants one complete observation per upload, but each sensor calls `add_readings` with only its own keys. Give `Destination` a `snapshot` flag: those destinations queue a copy of the merged `latest_readings` instead of the partial readings.
- A proxy would only be worth it to backfill history or to fan out to several cloud services.

### Optional
- BME688: Pimoroni breakouts default to `0x76`, the same as the BME280, so move one to `0x77`. More useful indoors (gas/IAQ) than outdoors.
- Dewpoint as a reading (needed for Wunderground).
- Standard deviation of wind direction, to report "variable" wind (WMO).

## References

- Wind branch commit `dde98db`: Enviro-derived `io.py`, `helpers_old.py`, `wunderground.py`, `rain.py`, `sensors/wind.py` (reference only).
- `c:\git\pico-clock`: `src/lib/utimezone/`; branch `23-...` networking.
- `c:\git\smibhid`: `src/lib/utils.py` folder/file helpers (pattern used here).

## Ways of working

- New feature branches from `main`. Stack PRs when they depend on each other. Merge commits only; head branches are deleted automatically on merge.
- Keep edits concise and in the existing style, without heavy comments. Leave changes uncommitted for review in VS Code diffs before committing.
- On the board, `config.py` has `LOG_HANDLERS = ["Console"]` (avoids flash wear) and `DESTINATIONS = []`. Update the board copy when new config keys are added.
