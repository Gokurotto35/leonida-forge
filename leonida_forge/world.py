"""Where and when the game starts when the save loads. EXPERIMENTAL: neither is tested on a PS5 yet.

SimpleVariables ($0x765fb4e3): GameClockHour / Minute / Second / Day / Month / Year (our slot 2: 18:10:31 on
31.9.2019), WeatherTypeSeason (joaat("autumn") in our saves; cracked here) and WeatherTypeCycle (not cracked yet).
PlayerPed ($0xe528fe31): Position {$x, $y, $z}, the character's spot. Between slots 1 and 2 of our A/B test the
position moved as the player did, and the clock with the time played, so both are the game's own figures. Whether
the game keeps them on load (a mission or safehouse start may override them) is what a PS5 test shows.
"""

from __future__ import annotations

import re

from . import rawjson
from .jsav import Jsav
from .paths import get_value, resolve, set_value

LIMIT_XY, Z_RANGE = 12000.0, (-300.0, 3000.0)          # far wider than the map; refuses typos like 16730


def set_clock(save: Jsav, text: str) -> str:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", text.strip())
    if not m:
        raise ValueError("clock takes HH:MM or HH:MM:SS")
    h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if not (0 <= h < 24 and 0 <= mi < 60 and 0 <= se < 60):
        raise ValueError("not a time of day")
    old = []
    for name, v in (("GameClockHour", h), ("GameClockMinute", mi), ("GameClockSecond", se)):
        blk, parent, key = resolve(save, "code/SimpleVariables/" + name)
        old.append(int(get_value(parent, key)))
        set_value(parent, key, rawjson.number(v))
        blk.touch()
    return "game clock %02d:%02d:%02d -> %02d:%02d:%02d" % (*old, h, mi, se)


def position(save: Jsav) -> tuple[float, float, float]:
    out = []
    for axis in ("$x", "$y", "$z"):
        _, parent, key = resolve(save, "code/PlayerPed/Position/" + axis)
        out.append(float(get_value(parent, key)))
    return tuple(out)


def set_position(save: Jsav, x: float, y: float, z: float) -> str:
    if abs(x) > LIMIT_XY or abs(y) > LIMIT_XY or not Z_RANGE[0] <= z <= Z_RANGE[1]:
        raise ValueError("that's far outside the map (x and y within ±%d, z %d to %d)" % (LIMIT_XY, *Z_RANGE))
    old = position(save)
    for axis, v in (("$x", x), ("$y", y), ("$z", z)):
        blk, parent, key = resolve(save, "code/PlayerPed/Position/" + axis)
        set_value(parent, key, rawjson.number(float(v)))
        blk.touch()
    return "position (%.1f, %.1f, %.1f) -> (%.1f, %.1f, %.1f)" % (*old, x, y, z)
