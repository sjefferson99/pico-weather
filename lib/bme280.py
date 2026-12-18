from machine import I2C, Pin
from lib.drivers.bme280 import BME280Driver
from config import I2C_ID, I2C_PINS, BME280_ADDRESS, HEIGHT_ABOVE_SEA_LEVEL_M
from lib.ulogging import uLogger
from lib.weather_data import WeatherData
from time import ticks_ms
from lib.helpers import get_sea_level_pressure
from lib.utils import async_sleep_until_next

class BME280:
    
    def __init__(self) -> None:
        """
        Init BME280 sensor
        """
        self.logger = uLogger("BME280")
        self.logger.info("Init BME280")
        self.i2c = I2C(I2C_ID, sda=Pin(I2C_PINS["sda"]), scl=Pin(I2C_PINS["scl"]))
        self.sensor = BME280Driver(self.i2c, BME280_ADDRESS)

    async def async_get_readings(self) -> dict:
        """
        Return a set of readings from the BME280 chip in a dictionary.
        {"temperature": float degrees c,"pressure": float mbar, "humidity": int %}
        """
        temperature, pressure, humidity = await self.sensor.async_read()
        readings = {}
        readings["temperature"] = round(temperature, 2)
        readings["pressure"] = round(pressure / 100, 2)
        readings["humidity"] = round(humidity, 2)

        self.logger.info(f"BME 280 readings collected: {readings}")

        return readings
    
    async def async_poll_readings(self, weather_data: WeatherData, poll_frequency_s: int) -> None:
        """
        Async polling of BME280 sensor at a set frequency, on a fixed schedule, returns readings to weather_data object passed.
        """
        deadline = ticks_ms()
        while True:
            try:
                readings = await self.async_get_readings()
                readings["sea_level_pressure"] = round(get_sea_level_pressure(readings["pressure"], readings["temperature"], HEIGHT_ABOVE_SEA_LEVEL_M), 2)
                weather_data.add_readings(readings)
            except Exception as e:
                self.logger.error(f"Failed to add reading to weather data: {e}")
            deadline = await async_sleep_until_next(deadline, poll_frequency_s * 1000)