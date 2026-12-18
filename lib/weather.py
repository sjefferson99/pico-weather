from lib.ulogging import uLogger
from lib.bme280 import BME280
from lib.networking import WirelessNetwork
from asyncio import create_task, get_event_loop, Event, sleep
from time import gmtime, time, ticks_ms, ticks_diff
from machine import WDT
from lib.weather_data import WeatherData
from config import BME280_POLL_FREQUENCY, WATCHDOG_ENABLED, WATCHDOG_TIMEOUT_MS, WEB_SERVER_ENABLED, WIND_ENABLED, WIND_REPORT_SECONDS

class WeatherStation:
    """
    Weather Station class to load avaailble sensors and configure sensor polling and data upload services.
    """
    def __init__(self) -> None:
        self.log = uLogger("WeatherStation")
        self.log.info("Init Weather Station")
        self.bme280 = BME280()
        self.wind = None
        if WIND_ENABLED:
            from lib.wind import Wind
            self.wind = Wind()
        self.wifi = WirelessNetwork()
        self.time_synced = Event()
        self.wifi.set_ntp_sync_callback(self.on_time_sync)
        self.weather_data = WeatherData()
        self.boot_ticks = ticks_ms()
        self.boot_time = None
        self.web_server = None
        if WEB_SERVER_ENABLED:
            from lib.web_server import WebServer
            self.web_server = WebServer(self)
        self.loop = get_event_loop()

    def startup(self) -> None:
        """
        Start weather data services
        """
        self.log.info("Starting Weather Station")
        if WATCHDOG_ENABLED:
            create_task(self.async_feed_watchdog())
        self.wifi.startup()
        self.weather_data.startup()
        if self.wind:
            self.wind.startup()
        if self.web_server:
            create_task(self.web_server.async_serve())
        create_task(self.async_start_sensor_polls())
        
        self.loop.run_forever()

    def on_time_sync(self, _timestamp: tuple) -> None:
        if self.boot_time is None:
            self.boot_time = time() - ticks_diff(ticks_ms(), self.boot_ticks) // 1000
        self.time_synced.set()

    def uptime_seconds(self) -> int:
        """
        Seconds since the station started. Uses ticks_ms until the first time sync, as ticks_diff is only valid for ~6 days.
        """
        if self.boot_time is None:
            return ticks_diff(ticks_ms(), self.boot_ticks) // 1000
        return time() - self.boot_time

    async def async_start_sensor_polls(self) -> None:
        """
        Wait for a valid clock before polling sensors, so readings get a real timestamp.
        """
        if gmtime()[0] < 2022:
            self.log.info("Waiting for time sync before polling sensors")
            await self.time_synced.wait()
        create_task(self.bme280.async_poll_readings(self.weather_data, BME280_POLL_FREQUENCY))
        if self.wind:
            create_task(self.wind.async_report_readings(self.weather_data, WIND_REPORT_SECONDS))

    async def async_feed_watchdog(self) -> None:
        """
        Reset the board if the event loop is blocked for longer than WATCHDOG_TIMEOUT_MS.
        """
        self.log.info(f"Starting watchdog with {WATCHDOG_TIMEOUT_MS}ms timeout")
        wdt = WDT(timeout=WATCHDOG_TIMEOUT_MS)
        while True:
            wdt.feed()
            await sleep(1)
