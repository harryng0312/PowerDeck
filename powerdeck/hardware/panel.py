"""Refresh rates a screen declares in its EDID.

Steam's frontend can report less than the panel does (60 Hz for a 120 Hz
GPD Win 5), so the frame limit slider asks the panel itself.
"""
from __future__ import annotations

import glob
import os
from typing import Dict, List, Optional, Tuple

HEADER = bytes([0, 255, 255, 255, 255, 255, 255, 0])
BLOCK = 128
BUILT_IN = ("eDP", "LVDS", "DSI")


def _timing_rate(clock_hz: int, hactive: int, hblank: int, vactive: int, vblank: int) -> Optional[int]:
    total = (hactive + hblank) * (vactive + vblank)
    return round(clock_hz / total) if total else None


def _detailed_timing(d: bytes) -> Optional[int]:
    """Rate of an 18-byte detailed timing descriptor; None if it is not one."""
    clock = d[0] | d[1] << 8
    if not clock:
        return None
    return _timing_rate(
        clock * 10_000,
        d[2] | (d[4] >> 4) << 8, d[3] | (d[4] & 15) << 8,
        d[5] | (d[7] >> 4) << 8, d[6] | (d[7] & 15) << 8,
    )


def _display_id_rates(ext: bytes) -> List[int]:
    """Type I (DisplayID 1.x) and type VII (2.0) detailed timings."""
    rates: List[int] = []
    end = min(5 + ext[2], BLOCK - 1)
    at = 5
    while at + 3 <= end:
        tag, length = ext[at], ext[at + 2]
        unit = {0x03: 10_000, 0x22: 1_000}.get(tag)
        for i in range(at + 3, at + 3 + length - 19, 20) if unit else ():
            t = ext[i:i + 20]
            if len(t) < 20:
                break
            word = lambda o: (t[o] | t[o + 1] << 8) + 1  # noqa: E731
            rate = _timing_rate((int.from_bytes(t[:3], "little") + 1) * unit,
                                word(4), word(6), word(12), word(14))
            if rate:
                rates.append(rate)
        if not tag and not length:
            break
        at += 3 + length
    return rates


def refresh_range(edid: bytes, limits: bool = True) -> Optional[Tuple[Optional[int], int]]:
    """(lowest, highest) refresh rate the EDID declares; lowest may be unknown.

    ``limits`` counts the display range limits, which are a VRR panel's real
    span but on an ordinary monitor can exceed every mode it has."""
    if len(edid) < BLOCK or edid[:8] != HEADER:
        return None
    lowest: Optional[int] = None
    rates: List[int] = []
    for at in (54, 72, 90, 108):
        d = edid[at:at + 18]
        rate = _detailed_timing(d)
        if rate:
            rates.append(rate)
        elif limits and d[3] == 0xFD and d[6]:  # display range limits
            lowest = d[5] or None
            rates.append(d[6])
    for start in range(BLOCK, len(edid) - BLOCK + 1, BLOCK):
        ext = edid[start:start + BLOCK]
        if ext[0] == 0x02 and ext[2] >= 4:  # CTA-861
            for at in range(ext[2], BLOCK - 18, 18):
                rate = _detailed_timing(ext[at:at + 18])
                if not rate:
                    break
                rates.append(rate)
        elif ext[0] == 0x70:  # DisplayID
            rates.extend(_display_id_rates(ext))
    return (lowest, max(rates)) if rates else None


def _read(path: str, limits: bool) -> Optional[Dict[str, Optional[int]]]:
    try:
        with open(path, "rb") as f:
            found = refresh_range(f.read(), limits)
    except OSError:
        return None
    return {"min": found[0], "max": found[1]} if found else None


def _connected(connector: str) -> bool:
    try:
        with open(os.path.join(connector, "status")) as f:
            return f.read().strip() == "connected"
    except OSError:
        return False


def built_in_refresh(root: str = "/sys/class/drm") -> Optional[Dict[str, Optional[int]]]:
    """{"min", "max"} of the built-in screen, or None if it cannot be read."""
    for name in BUILT_IN:
        for path in sorted(glob.glob(os.path.join(root, f"card*-{name}-*", "edid"))):
            found = _read(path, limits=True)
            if found:
                return found
    return None


def external_refresh(root: str = "/sys/class/drm") -> Optional[Dict[str, Optional[int]]]:
    """The same for a connected external screen; the fastest if there are several."""
    screens = []
    for connector in sorted(glob.glob(os.path.join(root, "card*-*"))):
        kind = os.path.basename(connector).split("-")[1]
        if kind in BUILT_IN or not _connected(connector):
            continue
        found = _read(os.path.join(connector, "edid"), limits=False)
        if found:
            # A range's lower end means nothing without its upper one.
            screens.append({"min": None, "max": found["max"]})
    return max(screens, key=lambda s: s["max"], default=None)
