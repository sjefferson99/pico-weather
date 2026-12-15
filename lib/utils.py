from time import sleep
from machine import Pin
import uasyncio
from lib.ulogging import uLogger
from os import listdir, mkdir

def check_and_create_folder(logger: uLogger, path: str, folder: str) -> bool:
    """
    Check if folder exists under path, creating it if not. path may or
    may not have a trailing slash.
    """
    logger.info(f"Checking for {folder} in {path}")
    try:
        if folder not in listdir(path[0:-1] if path.endswith("/") else path):
            logger.info(f"{folder} does not exist in {path} - creating")
            mkdir(path + folder)
            logger.info(f"{path + folder} folder created")
        else:
            logger.info(f"{folder} exists in {path}")
        return True
    except Exception as e:
        logger.error(f"Failed to check for {folder} in {path}: {e}")
        return False

def check_and_create_file(logger: uLogger, path: str, file: str) -> bool:
    """
    Check if file exists in path, creating it empty if not. path must have a
    trailing slash.
    """
    logger.info(f"Checking for {file} in {path}")
    try:
        if file not in listdir(path):
            logger.info(f"{file} does not exist in {path} - creating")
            with open(path + file, "w") as f:
                f.write("")
            logger.info(f"{file} created in {path}")
        else:
            logger.info(f"{file} exists in {path}")
        return True
    except Exception as e:
        logger.error(f"Failed to check for {file} in {path}: {e}")
        return False

class StatusLED:
    """
    Instantiate an LED on a GPIO pin or leave pin unset for onboard LED.
    Info log level output of state changes.
    Supports sync and async flash functions taking count and frequency arguments.
    """
    def __init__(self, gpio_pin: int = -1) -> None:
        self.logger = uLogger("Status_LED")
        if gpio_pin > -1:
            self.status_led = Pin(gpio_pin, Pin.OUT)
            self.pin_id = gpio_pin
        else:
            self.status_led = Pin("LED", Pin.OUT)
            self.pin_id = "LED"
    
    def on(self) -> None:
        """"Turn the LED on"""
        self.logger.info(f"Pin {self.pin_id}: LED on")
        self.status_led.on()

    def off(self) -> None:
        """"Turn the LED off"""
        self.logger.info(f"Pin {self.pin_id}: LED off")
        self.status_led.off()

    async def async_flash(self, count: int, hz: float) -> None:
        """Flash the LED a number of times at a given frequency using async awaits on the sleep function."""
        self.off()
        sleep_duration = (1 / hz) / 2
        for unused in range(count):
            await uasyncio.sleep(sleep_duration)
            self.on()
            await uasyncio.sleep(sleep_duration)
            self.off()
    
    async def async_constant_flash(self, hz: float) -> None:
        """
        Flash the LED constantly at a given frequency using async awaits on the sleep function.
        This should be started by task = asyncio.create_task() and cancelled with task.cancel().
        """
        self.off()
        sleep_duration = (1 / hz) / 2
        while True:
            await uasyncio.sleep(sleep_duration)
            self.on()
            await uasyncio.sleep(sleep_duration)
            self.off()
    
    def flash(self, count: int, hz: float) -> None:
        """Flash the LED a number of times at a given frequency using standrad blocking sleep function."""
        self.off()
        sleep_duration = (1 / hz) / 2
        for unused in range(count):
            sleep(sleep_duration)
            self.on()
            sleep(sleep_duration)
            self.off()
