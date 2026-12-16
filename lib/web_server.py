from lib.ulogging import uLogger
from microdot import Microdot
from asyncio import sleep
from time import time
from gc import mem_free
from sys import implementation
from config import WEB_SERVER_PORT

class WebServer:
    """
    HTTP API serving the latest readings and station status as JSON, for Home Assistant to poll.
    """
    def __init__(self, station) -> None:
        self.log = uLogger("WebServer")
        self.log.info("Init Web Server")
        self.station = station
        self.port = WEB_SERVER_PORT
        self.app = Microdot()
        self.app.get("/api/readings")(self.readings)
        self.app.get("/api/status")(self.status)
        self.app.errorhandler(400)(self.bad_request)
        self.app.errorhandler(404)(self.not_found)
        self.app.errorhandler(405)(self.method_not_allowed)
        self.app.errorhandler(413)(self.payload_too_large)
        self.app.errorhandler(500)(self.server_error)

    async def async_serve(self) -> None:
        """
        Run the web server, restarting it if it stops.
        """
        while True:
            try:
                self.log.info(f"Starting web server on port {self.port}")
                await self.app.start_server(host="0.0.0.0", port=self.port)
                self.log.error("Web server stopped")
            except Exception as e:
                self.log.error(f"Web server failed: {e}")
            await sleep(10)

    def readings(self, request) -> tuple:
        weather_data = self.station.weather_data
        if weather_data.latest_timestamp is None:
            return {"error": "No readings yet"}, 503
        return {
            "timestamp": weather_data.latest_timestamp,
            "age_seconds": time() - weather_data.latest_timestamp,
            "readings": weather_data.latest_readings,
        }, 200

    def status(self, request) -> dict:
        wifi = self.station.wifi
        try:
            rssi = wifi.wlan.status("rssi")
        except Exception:
            rssi = None
        try:
            cached_entries = self.station.weather_data.cached_entry_count()
        except Exception:
            cached_entries = None
        return {
            "hostname": wifi.hostname,
            "ip": wifi.ip,
            "rssi": rssi,
            "uptime_seconds": self.station.uptime_seconds(),
            "time_synced": self.station.time_synced.is_set(),
            "free_memory": mem_free(),
            "cached_entries": cached_entries,
            "firmware": ".".join(str(part) for part in implementation.version[:3]),
        }

    def bad_request(self, request) -> tuple:
        return {"error": "Bad request"}, 400

    def not_found(self, request) -> tuple:
        return {"error": "Not found"}, 404

    def method_not_allowed(self, request) -> tuple:
        return {"error": "Method not allowed"}, 405

    def payload_too_large(self, request) -> tuple:
        return {"error": "Payload too large"}, 413

    def server_error(self, request) -> tuple:
        return {"error": "Internal server error"}, 500
