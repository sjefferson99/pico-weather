from machine import Pin, Timer
from micropython import alloc_emergency_exception_buf
from asyncio import create_task, sleep_ms
from time import ticks_ms, ticks_diff
from lib.ulogging import uLogger
from lib.weather_data import WeatherData
from lib.utils import async_sleep_until_next
from config import WIND_SPEED_PIN, WIND_DEBOUNCE_MS, WIND_MS_PER_HZ

alloc_emergency_exception_buf(100)

COUNT_MASK = 0x3FFFFFFF
SAMPLE_MS = 250
GUST_SAMPLES = 12

def closures_since(count: int, previous: int) -> int:
    """
    Closures between two readings of the wrapping count.
    """
    return (count - previous) & COUNT_MASK

class Wind:
    """
    Wind sensors: counts anemometer switch closures by sampling the pin every 1 ms.
    Every 0.25 s the closures are added to the report period and a 3 s gust window.
    """
    def __init__(self) -> None:
        self.log = uLogger("Wind")
        self.log.info("Init Wind")
        self.closures = 0
        self.speed_pin = Pin(WIND_SPEED_PIN, Pin.IN, Pin.PULL_UP)
        self.speed_state = self.speed_pin.value()
        self.speed_run = 0
        self.speed_timer = Timer(-1, mode=Timer.PERIODIC, freq=1000, callback=self.on_speed_sample, hard=True)
        self.reset_period()

    def startup(self) -> None:
        """
        Start sampling. Reporting is started separately, once the clock is set.
        """
        create_task(self.async_sample())

    def reset_period(self) -> None:
        self.period_closures = 0
        self.period_ms = 0
        self.period_gust = 0.0

    def speed(self, closures: int, ms: int) -> float:
        """
        Mean speed in m/s from closures counted over ms milliseconds.
        """
        return closures * 1000 / ms * WIND_MS_PER_HZ

    def on_speed_sample(self, _timer: Timer) -> None:
        """
        Hard IRQ, so it must not allocate. The level only changes after WIND_DEBOUNCE_MS samples in a row disagree with it, so bounce is ignored.
        A change from open (1) to closed (0) is a closure. The count wraps at 30 bits to stay a small int, so read it as a difference with closures_since().
        """
        if self.speed_pin.value() == self.speed_state:
            self.speed_run = 0
            return
        self.speed_run += 1
        if self.speed_run >= WIND_DEBOUNCE_MS:
            self.speed_state ^= 1
            self.speed_run = 0
            if self.speed_state == 0:
                self.closures = (self.closures + 1) & COUNT_MASK

    async def async_sample(self) -> None:
        """
        Every 0.25 s, add the closures and the measured time since the last sample to the report period.
        A 12 sample running sum gives the 3 s gust; the highest since the last report is kept.
        """
        window_closures = [0] * GUST_SAMPLES
        window_ms = [0] * GUST_SAMPLES
        window_closures_sum = 0
        window_ms_sum = 0
        index = 0
        window_full = False
        previous_count = self.closures
        previous_ticks = ticks_ms()
        while True:
            await sleep_ms(SAMPLE_MS)
            count = self.closures
            now = ticks_ms()
            closures = closures_since(count, previous_count)
            ms = ticks_diff(now, previous_ticks)
            previous_count = count
            previous_ticks = now
            self.period_closures += closures
            self.period_ms += ms
            window_closures_sum += closures - window_closures[index]
            window_ms_sum += ms - window_ms[index]
            window_closures[index] = closures
            window_ms[index] = ms
            index = (index + 1) % GUST_SAMPLES
            if index == 0:
                window_full = True
            if window_full:
                gust = self.speed(window_closures_sum, window_ms_sum)
                if gust > self.period_gust:
                    self.period_gust = gust

    def take_readings(self) -> dict:
        """
        Mean speed and highest gust since the last report, then start a new period.
        """
        readings = {
            "wind_speed": round(self.speed(self.period_closures, self.period_ms), 2),
            "wind_gust": round(self.period_gust, 2),
        }
        self.reset_period()
        self.log.info(f"Wind readings collected: {readings}")
        return readings

    async def async_report_readings(self, weather_data: WeatherData, report_seconds: int) -> None:
        """
        Every report_seconds, on a fixed schedule, add the wind readings for the period to weather_data.
        """
        self.reset_period()
        deadline = ticks_ms()
        while True:
            deadline = await async_sleep_until_next(deadline, report_seconds * 1000)
            try:
                weather_data.add_readings(self.take_readings())
            except Exception as e:
                self.log.error(f"Failed to add reading to weather data: {e}")
