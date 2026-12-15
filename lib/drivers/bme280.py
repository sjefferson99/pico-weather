from struct import unpack
from time import sleep_ms
import asyncio

class BME280Driver:
    """
    Minimal BME280 driver using machine.I2C, forced mode with 1x oversampling (Bosch weather monitoring profile).
    async_read() returns (temperature C, pressure Pa, humidity %).
    """
    CHIP_ID = 0x60

    def __init__(self, i2c, address: int = 0x76) -> None:
        self.i2c = i2c
        self.address = address
        chip_id = self.i2c.readfrom_mem(self.address, 0xD0, 1)[0]
        if chip_id != self.CHIP_ID:
            raise RuntimeError(f"Unexpected chip ID 0x{chip_id:02X} at address 0x{address:02X}, expected BME280 (0x60)")
        self.i2c.writeto_mem(self.address, 0xE0, b"\xB6")
        sleep_ms(5)
        self.load_calibration()
        self.i2c.writeto_mem(self.address, 0xF5, b"\x00")

    def load_calibration(self) -> None:
        (self.T1, self.T2, self.T3,
         self.P1, self.P2, self.P3, self.P4, self.P5, self.P6, self.P7, self.P8, self.P9,
         self.H1) = unpack("<HhhHhhhhhhhhxB", self.i2c.readfrom_mem(self.address, 0x88, 26))

        e = self.i2c.readfrom_mem(self.address, 0xE1, 7)
        self.H2 = unpack("<h", e[0:2])[0]
        self.H3 = e[2]
        self.H4 = (self.signed_byte(e[3]) << 4) | (e[4] & 0x0F)
        self.H5 = (self.signed_byte(e[5]) << 4) | (e[4] >> 4)
        self.H6 = self.signed_byte(e[6])

    def signed_byte(self, value: int) -> int:
        return value - 256 if value > 127 else value

    async def async_read_raw(self) -> tuple:
        self.i2c.writeto_mem(self.address, 0xF2, b"\x01")
        self.i2c.writeto_mem(self.address, 0xF4, b"\x25")
        await asyncio.sleep_ms(10)
        for unused in range(10):
            if not self.i2c.readfrom_mem(self.address, 0xF3, 1)[0] & 0x08:
                break
            await asyncio.sleep_ms(2)

        d = self.i2c.readfrom_mem(self.address, 0xF7, 8)
        adc_p = (d[0] << 12) | (d[1] << 4) | (d[2] >> 4)
        adc_t = (d[3] << 12) | (d[4] << 4) | (d[5] >> 4)
        adc_h = (d[6] << 8) | d[7]
        return adc_t, adc_p, adc_h

    async def async_read(self) -> tuple:
        adc_t, adc_p, adc_h = await self.async_read_raw()

        var1 = (adc_t / 16384.0 - self.T1 / 1024.0) * self.T2
        var2 = ((adc_t / 131072.0 - self.T1 / 8192.0) ** 2) * self.T3
        t_fine = var1 + var2
        temperature = t_fine / 5120.0

        var1 = t_fine / 2.0 - 64000.0
        var2 = var1 * var1 * self.P6 / 32768.0
        var2 = var2 + var1 * self.P5 * 2.0
        var2 = var2 / 4.0 + self.P4 * 65536.0
        var1 = (self.P3 * var1 * var1 / 524288.0 + self.P2 * var1) / 524288.0
        var1 = (1.0 + var1 / 32768.0) * self.P1
        if var1 == 0:
            pressure = 0.0
        else:
            pressure = 1048576.0 - adc_p
            pressure = (pressure - var2 / 4096.0) * 6250.0 / var1
            var1 = self.P9 * pressure * pressure / 2147483648.0
            var2 = pressure * self.P8 / 32768.0
            pressure = pressure + (var1 + var2 + self.P7) / 16.0

        h = t_fine - 76800.0
        h = (adc_h - (self.H4 * 64.0 + self.H5 / 16384.0 * h)) * (self.H2 / 65536.0 * (1.0 + self.H6 / 67108864.0 * h * (1.0 + self.H3 / 67108864.0 * h)))
        h = h * (1.0 - self.H1 * h / 524288.0)
        humidity = min(max(h, 0.0), 100.0)

        return temperature, pressure, humidity
