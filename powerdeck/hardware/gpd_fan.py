"""GPD handheld fans through the kernel's gpd-fan hwmon driver.

pwm1_enable takes 2 = the device (EC) controls the fan, 1 = manual,
0 = full speed. 0 is never written. pwm1 is 0-255 and only accepted in
manual mode; entering manual mode runs the fan at full speed until pwm1 is
written. On the Win 5 the driver sends the same value to both fans.
"""

from __future__ import annotations

import glob
import os
from typing import Optional

from ._sysfs import read_sysfs, write_sysfs

HWMON_ROOT = "/sys/class/hwmon"
DRIVER = "gpdfan"
TEMP_SENSORS = ("k10temp", "amdgpu")
MANUAL = "1"
AUTO = "2"


def _hwmon(name: str) -> Optional[str]:
    for path in sorted(glob.glob(os.path.join(HWMON_ROOT, "hwmon*", "name"))):
        if read_sysfs(path) == name:
            return os.path.dirname(path)
    return None


def _number(name: str, attr: str) -> Optional[int]:
    base = _hwmon(name)
    if not base:
        return None
    try:
        return int(read_sysfs(os.path.join(base, attr)))
    except ValueError:
        return None


def enable_path() -> Optional[str]:
    base = _hwmon(DRIVER)
    return os.path.join(base, "pwm1_enable") if base else None


def is_available() -> bool:
    return _hwmon(DRIVER) is not None


def read_temp() -> Optional[int]:
    """The hotter of the CPU and GPU sensors in degrees C."""
    readings = [_number(name, "temp1_input") for name in TEMP_SENSORS]
    valid = [value for value in readings if value and value > 0]
    return round(max(valid) / 1000) if valid else None


def read_rpm() -> Optional[int]:
    return _number(DRIVER, "fan1_input")


def is_manual() -> bool:
    path = enable_path()
    return bool(path) and read_sysfs(path) == MANUAL


def set_auto() -> bool:
    path = enable_path()
    return bool(path) and write_sysfs(path, AUTO)


def set_percent(percent: int) -> bool:
    base = _hwmon(DRIVER)
    if not base:
        return False
    if not is_manual() and not write_sysfs(os.path.join(base, "pwm1_enable"), MANUAL):
        return False
    value = round(max(0, min(100, percent)) * 255 / 100)
    return write_sysfs(os.path.join(base, "pwm1"), str(value))
