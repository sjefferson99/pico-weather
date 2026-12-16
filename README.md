# Pico Weather
## Overview
Pico based weather station inspired by the [Pimoroni-enviro weather board.](https://github.com/pimoroni/enviro)

The Pimoroni Enviro solution was aimed at using the Pico W to power a number of different environment monitoring solutions (including a weather station), with a focus on low powered devices making infrequent readings with a low power sleep state so they could last months on one set of batteries.

I encountered issues with the board occasionally crashing, which I can only assume is related to the fancy RTC wake board from sleep circuitry, as the code seems to be error free.

I also wanted something slightly different in that I was willing to power the unit permanently and improve measurement precision and improve destination flexibility as wifi power use was no longer a concern. As my [fork](https://github.com/sjefferson99/enviro) was departing too far from the Pimoroni Enviro intended approach, I am recreating the concepts in that repo in a new implementation here.

## Target improvements
- Doesn't crash
- Reduce reliance and use of the flash filesystem to only be needed on upload failures
- Improve poll frequency of the wind speed and direction to 4 times a second to match the MET office approach for average and gust wind speed recordings
- Add weather underground as a potential destination
- Adjust pressure to sea level to match MET office expectations
- Add rain per hour and day to meet Wunderground API requirements
- Support multiple destinations, so extra or debug data can be sent to InfluxDB while still logging to Wunderground
- Move BME280 off the main board that was dissipating heat from the pico processor and power regulator to improve temperature accuracy
- Move to fully async code

## What works so far
- Doesn't crash
- Filesystem only used to cache failed uploads
- Fully async
- BME280 offboard (There is no board yet) and polling readings
- InfluxDB destination
- Sea level pressure compensation
- Configurable multiple destinations
- HTTP API for Home Assistant to poll

## Development
### Firmware
Runs on standard MicroPython firmware for the Pico W or Pico 2 W: [MicroPython downloads](https://micropython.org/download/)

## Wiring
### BME280
I2C bus 0: SDA to GP0 (pin 1), SCL to GP1 (pin 2), plus 3V3(OUT) (pin 36) and GND. Set `I2C_PINS` and `BME280_ADDRESS` in `config.py`.

### Wind and rain sensors
The wind and rain sensors plug into two RJ11 (6P4C) sockets with free wire ends, soldered to the Pico as below. The anemometer plugs into the wind vane, and the vane's cable carries both. The connections follow the [Pimoroni Enviro Weather schematic](https://cdn.shopify.com/s/files/1/0174/1800/files/enviro_weather_schematic.pdf), with one change: the rain return goes to GND, not 3V3.

![RJ11 sensor wiring](docs/images/wiring.svg)

- **Wind vane** (outer pair, contacts 2 and 5): a resistance that changes with direction. R1 (10k, from 3V3(OUT) to the ADC pin) makes a voltage divider, which the direction table in the code assumes. Use AGND for its return.
- **Anemometer** (inner pair, contacts 3 and 4): a reed switch that closes as the cups turn. Uses the internal pull-up.
- **Rain gauge** (inner pair, contacts 3 and 4): a reed switch that closes on each bucket tip. Enviro wired it to 3V3 with a pull-down, but the RP2350's internal pull-down is unreliable (erratum E9), so wire it to GND and use the internal pull-up.
- Wire colours vary between cables. Find each pair with a meter: the vane pair reads a resistance, and the switch pairs show continuity briefly as the cups turn or the bucket tips. None of them has a polarity.
- The GP pins are set in `config.py`, so wire to any free pins and update them. The ADC is only on GP26-28. Avoid GP0/1 (I2C) and GP23-25 and GP29, which the Pico W uses.

## HTTP API
A small HTTP server on the station serves the latest readings and status as JSON, for Home Assistant or anything else on the LAN to poll. It is plain http with no authentication, so keep the station on a trusted network or VLAN. Enable it and set the port with `WEB_SERVER_ENABLED` and `WEB_SERVER_PORT` in `config.py`.

The station holds only the most recent value of each reading, overwritten on every sensor poll. Nothing is queued for the client. Poll at about half the sensor interval (`BME280_POLL_FREQUENCY`) to see every reading. Use a destination such as InfluxDB for a complete history.

All responses are JSON. Errors return `{"error": "<message>"}` with status `400` for a malformed request, `404` for an unknown path, `405` for a method other than GET, `413` for a request body over 16 KB and `500` for a server fault.

### GET /api/readings
The latest value of each reading. `timestamp` is when the last reading arrived, in Unix seconds (UTC), and `age_seconds` is how long ago that was.
```
{
  "timestamp": 1765900000,
  "age_seconds": 42,
  "readings": {
    "temperature": 7.21,
    "humidity": 88.4,
    "pressure": 1002.31,
    "sea_level_pressure": 1013.9
  }
}
```
| Reading | Unit |
|---|---|
| `temperature` | °C |
| `humidity` | % |
| `pressure` | hPa, at the station |
| `sea_level_pressure` | hPa, adjusted with `HEIGHT_ABOVE_SEA_LEVEL_M` |

Returns `503` with `{"error": "No readings yet"}` until the first reading after boot, which waits for the first NTP sync.

### GET /api/status
Station diagnostics.
```
{
  "hostname": "Pico-Weather",
  "ip": "192.168.1.50",
  "rssi": -61,
  "uptime_seconds": 86400,
  "time_synced": true,
  "free_memory": 312000,
  "cached_entries": 0,
  "firmware": "1.27.0"
}
```
`rssi` is the Wi-Fi signal in dBm. `cached_entries` is the number of readings waiting in the upload retry cache. `rssi` and `cached_entries` are `null` if they can't be read.

## Home Assistant
Home Assistant polls `/api/readings` with the [RESTful integration](https://www.home-assistant.io/integrations/rest/). Give the station a DHCP reservation so its address doesn't change. If there is a firewall between them, allow Home Assistant to the station on TCP `WEB_SERVER_PORT`.

Add to `configuration.yaml`, replacing the address:
```yaml
rest:
  - resource: http://192.168.1.50/api/readings
    scan_interval: 30
    sensor:
      - name: "Weather station temperature"
        unique_id: pico_weather_temperature
        value_template: "{{ value_json.readings.temperature }}"
        availability: "{{ value_json.age_seconds < 300 }}"
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
      - name: "Weather station humidity"
        unique_id: pico_weather_humidity
        value_template: "{{ value_json.readings.humidity }}"
        availability: "{{ value_json.age_seconds < 300 }}"
        unit_of_measurement: "%"
        device_class: humidity
        state_class: measurement
      - name: "Weather station pressure"
        unique_id: pico_weather_sea_level_pressure
        value_template: "{{ value_json.readings.sea_level_pressure }}"
        availability: "{{ value_json.age_seconds < 300 }}"
        unit_of_measurement: "hPa"
        device_class: atmospheric_pressure
        state_class: measurement
```
The sensors are unavailable when the station can't be reached, before its first reading, or when the last reading is more than 5 minutes old. The same pattern works for `/api/status` if you want the diagnostics in Home Assistant.

## HTTPS
Destinations use plain http by default. MicroPython has no built-in list of trusted certificate authorities, so for an https URL you supply the root CA certificate that the server's certificate chains to. That is the CA, not the server's own certificate, so it keeps working when the server renews its certificate.

### Consider an https proxy first
For a cloud service such as InfluxDB Cloud, it is often simpler to run a reverse proxy on the LAN, such as nginx on a home server. The station sends http to the proxy, and the proxy forwards over https using its operating system's CA bundle. There are no certificates to manage on the Pico, it skips the TLS RAM and CPU cost, and the firewall only needs to allow station -> proxy. Only the LAN hop is unencrypted, which includes API tokens, so keep the station on a trusted network or VLAN.

Example nginx server block, with the station's `INFLUXDB_URL` set to `http://<proxy-ip>:8086`:
```
server {
    listen 8086;
    location / {
        proxy_pass https://<your-region>.cloud2.influxdata.com;
        proxy_ssl_server_name on;
        proxy_ssl_verify on;
        proxy_ssl_trusted_certificate /etc/ssl/certs/ca-certificates.crt;
    }
}
```

### Direct https from the Pico
1. Find the root CA for the site. In a browser, open the site, view the certificate and select the top certificate in the chain. Or run `openssl s_client -connect <host>:443 -showcerts </dev/null` and read the issuer of the last certificate listed. Download that root from the CA's website, for example ISRG Root X1 from [Let's Encrypt](https://letsencrypt.org/certificates/).
2. Convert it to DER: `openssl x509 -in root.pem -outform der -out ca.der`
3. Copy it to the board: `mpremote cp ca.der :ca.der`
4. Set `HTTPS_CA_CERT_FILE = "ca.der"` in `config.py` and use an `https://` URL for the destination.

The board's clock must be correct to check certificate dates, so https uploads only work after the first NTP sync.

### Errors
- `HTTPS_CA_CERT_FILE must be set in config to make https requests`: a destination URL is https but no CA file is configured.
- `OSError: [Errno 2] ENOENT`: `HTTPS_CA_CERT_FILE` points to a file that is not on the board.
- `MBEDTLS_ERR_X509_CERT_VERIFY_FAILED` or `-9984`: the server's certificate does not chain to the configured CA, the hostname does not match, or the board's clock is wrong. Check that the root matches the site's current chain.
- `MBEDTLS_ERR_X509_INVALID_FORMAT` or a similar parse error: the CA file is not DER. Convert it as shown above.
- Any other failure with a valid certificate: check the firmware is a recent MicroPython release, as older builds do not support `ssl` in `asyncio.open_connection`.
