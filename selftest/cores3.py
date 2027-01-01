# PetLink self-test for the M5Stack CoreS3 (UIFlow2 MicroPython).
import time

import M5
from selftest import SelfTest

M5.begin()
M5.Lcd.setRotation(1)
canvas = M5.Lcd.newCanvas(M5.Lcd.width(), M5.Lcd.height(), 16, True)
canvas.setFont(M5.Lcd.FONTS.DejaVu18)
test = SelfTest()
logged = None

while True:
    M5.update()
    now = time.ticks_ms()
    test.update(now)
    canvas.fillScreen(0x006000 if test.result == "PASS" else 0x800000 if test.result else 0x1E143C)
    canvas.setTextColor(0xFFFFFF)
    lines = test.lines(now)
    for i, line in enumerate(lines):
        canvas.drawString(line, 12, 12 + i * 30)
    canvas.push(0, 0)
    if logged is None or time.ticks_diff(now, logged) > 2000:
        logged = now
        print(" | ".join(lines[1:]))
    time.sleep_ms(20)
