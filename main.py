"""
Runs on standard MicroPython firmware for the Pico W or Pico 2 W.
"""

from lib.weather import WeatherStation

weather = WeatherStation()
weather.startup()
