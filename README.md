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

## Development
### Firmware
Runs on standard MicroPython firmware for the Pico W or Pico 2 W: [MicroPython downloads](https://micropython.org/download/)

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
