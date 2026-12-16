from lib.ulogging import uLogger
from asyncio import Event, sleep, create_task
from json import dumps, loads
from time import time, gmtime
from config import UPLOAD_RETRY_SECONDS, MAX_UPLOADS_PER_MIN, DESTINATIONS, CACHE_MAX_ENTRIES
from lib.destinations.destination import Destination
from lib.destinations.influxdb import InfluxDB
from lib.destinations.example import ExampleDestination
from lib.utils import check_and_create_folder, check_and_create_file

class WeatherData:
    """
    Register sensors for data gathering and upload watchers
    """
    def __init__(self) -> None:
        self.weather_data_payloads = []
        self.latest_timestamp = None
        self.latest_readings = {}
        self.log = uLogger("WeatherData")
        self.log.info("Init Weather Data")
        self.data_ready = Event()
        self.cache_path = "/data/"
        self.cache_file = self.cache_path + "weather_data_cache.txt"
        self.upload_retry_seconds = UPLOAD_RETRY_SECONDS
        self.max_upload_per_min = MAX_UPLOADS_PER_MIN
        self.cache_max_entries = CACHE_MAX_ENTRIES
        self.destinations = self.configure_destinations(DESTINATIONS)
        self.init_file_structure()

    def init_file_structure(self) -> None:
        check_and_create_folder(self.log, "/", "data")
        check_and_create_file(self.log, self.cache_path, "weather_data_cache.txt")

    def startup(self) -> None:
        """
        Start data watchers
        """
        self.log.info("Starting Weather Data services")
        create_task(self.async_data_watcher())
        create_task(self.async_cached_data_manager())
    
    def configure_destinations(self, names: list) -> dict:
        """
        Instantiate only the destinations listed in config.
        """
        classes = {"InfluxDB": InfluxDB, "Example": ExampleDestination}
        destinations = {}
        for name in names:
            if name not in classes:
                raise ValueError(f"Unknown destination '{name}' in DESTINATIONS")
            destinations[name] = classes[name]()
        return destinations

    async def async_data_watcher(self) -> None:
        """
        Watch for new data and upload not more frequently than max_upload_per_min.
        Cache data to file on upload failure.
        """
        while True:
            await self.data_ready.wait()
            self.log.info("Data ready to upload")
            self.data_ready.clear()
            payloads = self.weather_data_payloads
            self.weather_data_payloads = []
            try:
                failed_readings = await self.async_upload_payloads(payloads)
                self.cache_failed_payloads(failed_readings)
            
            except Exception as e:
                self.log.error(f"Failed to upload data: {e}")
                self.cache_failed_payloads(payloads)
            
            await sleep(60 / self.max_upload_per_min)
    
    def cache_failed_payloads(self, payloads: list) -> None:
        """
        Cache failed payloads for destinations that replay them, drop the rest.
        """
        to_cache = []
        for payload in payloads:
            destination = self.destinations.get(payload["destination"])
            if destination is not None and destination.cache_on_failure:
                to_cache.append(payload)
            else:
                self.log.warn(f"Not caching failed payload: {payload}")
        if len(to_cache) > 0:
            self.write_data_to_file(to_cache)

    def write_data_to_file(self, data: list) -> None:
        """
        Append passed in data to cache file.
        """
        self.log.info(f"Writing data to file: {data}")
        with open(self.cache_file, "a") as cache:
            for entry in data:
                cache.write(dumps(entry) + "\n")
        self.log.info("Data written to file")

    def trim_cache(self) -> str:
        """
        Drop the oldest cache entries beyond cache_max_entries and return the cache contents.
        """
        with open(self.cache_file, "r") as cache:
            lines = cache.readlines()

        if len(lines) > self.cache_max_entries:
            self.log.error(f"Cache over {self.cache_max_entries} entries, dropping the oldest {len(lines) - self.cache_max_entries}")
            lines = lines[-self.cache_max_entries:]
            with open(self.cache_file, "w") as cache:
                for line in lines:
                    cache.write(line)

        return "".join(lines)

    def cached_entry_count(self) -> int:
        """
        Return the number of readings waiting in the upload retry cache.
        """
        count = 0
        with open(self.cache_file, "r") as cache:
            for line in cache:
                if line.strip():
                    count += 1
        return count

    async def async_cached_data_manager(self) -> None:
        """
        Look for cached data and regularly retry upload.
        re-cache any failed uploads.
        """
        while True:
            self.log.info("Checking for cached data")
            cache_data = self.trim_cache()

            if len(cache_data) > 0:
                try:
                    self.log.info("Found cached data, retrying upload")
                    data = []
                    for line in cache_data.split("\n"):
                        if line == "":
                            continue
                        try:
                            payload = loads(line)
                        except ValueError:
                            self.log.error(f"Discarding invalid cache line: {line}")
                            continue
                        if payload["destination"] in self.destinations:
                            data.append(payload)
                        else:
                            self.log.error(f"Discarding cached payload for unconfigured destination: {payload}")
                    self.log.info(f"cached data: {data}")
                    failed_readings = await self.async_upload_payloads(data)

                    if data and len(failed_readings) == len(data):
                        self.log.error("All cached data failed to upload")
                    else:
                        with open(self.cache_file, "r") as cache:
                            appended = cache.read()[len(cache_data):]
                        with open(self.cache_file, "w") as cache:
                            for reading in failed_readings:
                                cache.write(dumps(reading) + "\n")
                            cache.write(appended)
                        if failed_readings:
                            self.log.error(f"Some data failed to upload and has been re-cached: {failed_readings}")
                        else:
                            self.log.info("All cached data uploaded")
                
                except Exception as e:
                    self.log.error(f"Failed to upload cached data: {e}")
            
            await sleep(self.upload_retry_seconds)

    async def async_upload_payloads(self, dataset: list) -> list:
        """
        Pass each set of readings in the dataset to the upload_readings method.
        Return any failed uploads for further processing.
        Dataset is a list of dicts {"destination": "<destination>, "data": {"timestamp": timestamp, "readings": {"key": value}}}
        """
        self.log.info(f"Uploading all payloads: {dataset}")
        failed_uploads = []
        for payload in dataset:
            self.log.info(f"Uploading payload: {payload["data"]} to {payload["destination"]}")
            result = await self.async_upload_payload(payload["data"], payload["destination"])
            if result == Destination.UPLOAD_FAILED:
                self.log.error(f"Failed to upload payload: {payload}")
                failed_uploads.append(payload)
            else:
                self.log.info(f"Payload uploaded successfully: {payload}")
        
        self.log.info(f"Failed payload uploads (if any): {failed_uploads}")
        return failed_uploads
    
    async def async_upload_payload(self, data: dict, destination: str) -> int:
        """
        Pass readings to the target upload destination.
        Format: {"timestamp": timestamp, "readings": {"key": value}}
        """
        try:
            self.log.info(f"Uploading data: {data} to: {destination}")
            
            destination_object = self.destinations.get(destination)
            if destination_object is None:
                raise ValueError(f"Destination object '{destination}' not found.")

            result = await destination_object.async_upload_data(data)
            return result

        except Exception as e:
            self.log.error(f"Failed to upload payload: {e}")
            return Destination.UPLOAD_FAILED
    
    def add_readings(self, data: dict) -> None:
        """
        Add timestamp to suplied reading data and add to the upload queue for all configured destinations.
        """
        self.log.info(f"Adding readings: {data}")
        if gmtime()[0] < 2022:
            raise ValueError("Invalid timestamp")
        timestamp = time()
        self.latest_timestamp = timestamp
        self.latest_readings.update(data)
        for destination in DESTINATIONS:
            readings = {"destination": destination, "data": {"timestamp": timestamp, "readings": data}}
            self.log.info(f"Readings added to upload queue as payload for destination: {readings}")
            self.weather_data_payloads.append(readings)
        self.data_ready.set()
