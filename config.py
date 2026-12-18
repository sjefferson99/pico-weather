## Logging
# Level 0-4: 0 = Disabled, 1 = Critical, 2 = Error, 3 = Warning, 4 = Info
LOG_LEVEL = 2
# Handlers: Populate list with zero or more of the following log output handlers (case sensitive): "Console", "File"
LOG_HANDLERS = ["Console", "File"]
# Max log file size in bytes, there will be a maximum of 2 files at this size created
LOG_FILE_MAX_SIZE = 10240

## WIFI
WIFI_SSID = ""
WIFI_PASSWORD = ""
WIFI_COUNTRY = "GB"
WIFI_CONNECT_TIMEOUT_SECONDS = 10
WIFI_CONNECT_RETRIES = 1
WIFI_RETRY_BACKOFF_SECONDS = 5
# Leave as none for MAC based unique hostname or specify a custom hostname string
CUSTOM_HOSTNAME = "Pico-Weather"
# Upload frequency management
UPLOAD_RETRY_SECONDS = 30
MAX_UPLOADS_PER_MIN = 10
# Abandon an HTTP request (connect, send and response) after this long
HTTP_TIMEOUT_SECONDS = 10
# Path on the board to a DER root CA certificate used to verify https servers. None for http only
HTTPS_CA_CERT_FILE = None
# Max readings kept in the upload retry cache, oldest dropped first. Each entry is ~200 bytes and replays load the whole cache into RAM
CACHE_MAX_ENTRIES = 300

## NTP - Minimum sync interval is 60 seconds to avoid NTP server blacklisting
NTP_HOST = "uk.pool.ntp.org"
NTP_SYNC_INTERVAL_SECONDS = 3600
# Used if DNS fails, or if the previous boot reset during the DNS lookup. None to disable
NTP_FALLBACK_IP = "162.159.200.123"
# Wait after DHCP before the first NTP DNS lookup, which blocks
NETWORK_SETTLE_SECONDS = 10
# After a reset during a DNS lookup, use only the fallback IP for this long before trying DNS again
NTP_DNS_RETRY_SECONDS = 3600

## Watchdog - resets the board if the event loop stalls. Disable while developing, as it also resets after Ctrl-C to the REPL
WATCHDOG_ENABLED = True
WATCHDOG_TIMEOUT_MS = 8000

## I2C - GP0/GP1 are on I2C bus 0
I2C_ID = 0
I2C_PINS = {"sda": 0, "scl": 1}

# Influxdb settings
INFLUXDB_ORG = ""
INFLUXDB_URL = ""
INFLUXDB_TOKEN = ""
INFLUXDB_BUCKET = ""
INFLUXDB_DEVICE = CUSTOM_HOSTNAME

# Weather underground settings
WUNDERGROUND_STATION_ID = None
WUNDERGROUND_STATION_KEY = None

# Height in metres above sea level for atmospheric pressure compensation
HEIGHT_ABOVE_SEA_LEVEL_M = 0

# BME280 - I2C address is 0x76 or 0x77 depending on the breakout's address jumper
BME280_ADDRESS = 0x76
BME280_POLL_FREQUENCY = 60

## Wind - pins follow the RJ11 wiring
WIND_ENABLED = True
# Anemometer reed switch to GND, using the internal pull-up
WIND_SPEED_PIN = 9
# The pin is sampled every 1 ms; a change counts once it has read the same this many times in a row
WIND_DEBOUNCE_MS = 3
# m/s per closure per second. 0.959 is from Enviro; the datasheet gives 0.667. Check against a reference anemometer
WIND_MS_PER_HZ = 0.959
# Mean speed and highest 3 s gust are reported over this period
WIND_REPORT_SECONDS = 60

## Web server - HTTP API for Home Assistant to poll, see README
WEB_SERVER_ENABLED = True
WEB_SERVER_PORT = 80

# Destination selection: Add one or more of the following to the list: "InfluxDB", "Example"
DESTINATIONS = ["InfluxDB", "Example"]
