from machine import Pin, Timer
from micropython import alloc_emergency_exception_buf
from lib.ulogging import uLogger
from config import WIND_SPEED_PIN, WIND_DEBOUNCE_MS

alloc_emergency_exception_buf(100)

COUNT_MASK = 0x3FFFFFFF

def closures_since(count: int, previous: int) -> int:
    """
    Closures between two readings of the wrapping count.
    """
    return (count - previous) & COUNT_MASK

class Wind:
    """
    Wind sensors: counts anemometer switch closures by sampling the pin every 1 ms.
    """
    def __init__(self) -> None:
        self.log = uLogger("Wind")
        self.log.info("Init Wind")
        self.closures = 0
        self.speed_pin = Pin(WIND_SPEED_PIN, Pin.IN, Pin.PULL_UP)
        self.speed_state = self.speed_pin.value()
        self.speed_run = 0
        self.speed_timer = Timer(-1, mode=Timer.PERIODIC, freq=1000, callback=self.on_speed_sample, hard=True)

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
