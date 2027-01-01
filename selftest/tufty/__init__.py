# PetLink self-test for the Tufty badge (MonaOS).
import sys

sys.path.insert(0, "/apps/petlink_test")
from selftest import SelfTest  # noqa: E402

badge.mode(HIRES | VSYNC)
test = SelfTest()


def update():
    test.update(badge.ticks)
    screen.pen = color.rgb(0, 96, 0) if test.result == "PASS" else color.rgb(128, 0, 0) if test.result else color.rgb(30, 20, 60)
    screen.clear()
    screen.font = font.ignore
    screen.pen = color.rgb(255, 255, 255)
    for i, line in enumerate(test.lines(badge.ticks)):
        screen.text(line, 12, 8 + i * 30)


def on_exit():
    test.link.close()


run(update)
