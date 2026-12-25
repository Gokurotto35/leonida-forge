"""What the missions a save hasn't finished yet still have to hand out or sell.

Owning those things early can get a mission stuck for good. With Bird in the Hand's clothes already in the wardrobe, the
wardrobe step of that mission showed players nothing but "Exit"; with every longarm owned, Gear Up had nothing left to
sell. So nothing here gives them until the mission is done.

The missions, their completion records and which garments belong to them were worked out by Save Garage from game-written
saves and players' reports (its engine/storyblock.py, GPL-3.0). The garments are the catalogue's story items, by the note
that says where each comes from.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from . import gamedata
from .jsav import Jsav

COMPLETION = 0x5299E475                     # ScriptGameCompletion: a record for every mission done
PATH = ("$0x24d043f2", "$0x5299e475", "$0x45a134ec", "$0x7ed0c5af")
K_ID = "$0xea0ddfb4"
LETTER = {"lucia": "L", "jason": "J"}


@dataclass(frozen=True)
class Mission:
    title: str
    done: tuple[int, ...]                   # any one of these records marks it finished
    own: tuple[str, ...] = ()               # the garments it gives or sells itself: how their notes start
    before: tuple[str, ...] = ()            # garments the story gives some time before it
    guns: tuple[int, ...] = ()              # the guns it sells Jason


MISSIONS = (
    Mission("Gear Up", (0x5CB7DB5C,), guns=(
        0x01B42DD9, 0x13A8DC79, 0x1CDD313E, 0x1FEF3CBD, 0x218CBD7D, 0x298D4E30, 0x2E40179C, 0x2F824957, 0x3A7F4DE1, 0x3DB03763,
        0x5694B416, 0x5DD5E66D, 0x62315124, 0x6EE185AC, 0x7115D13A, 0x73C0E6BD, 0x77080F3E, 0x8A47693C, 0x9A605B86, 0xA4C51AAE,
        0xACBF3E81, 0xB371B958, 0xC4E9D4ED, 0xCF339C0D, 0xD1882243, 0xD20C3144, 0xDD26FA33, 0xE685E32F, 0xF238661C, 0xF2FB85F4,
        0xF6A49C8C, 0xF6F083A9)),
    Mission("Thrillbillies", (0x03CDAD54,), own=("Sold at the Mud Club merch stall",)),
    Mission("Credit Check", (0x75C603D9,), own=("Credit Check (Chapter 3) gives",)),
    Mission("Hidden Charges", (0x6BF5FC36, 0x373641D7), before=("Given in Chapter 2 or 3, after Slam Dunk and before Hidden Charges",)),
    Mission("Too Much Baggage", (0xC9BB6DB9,), before=("Given early in Chapter 4, after Hidden Charges and before Too Much Baggage",)),
    Mission("Fresh Evidence", (0x71431E6F,), own=("Fresh Evidence gives",)),
    Mission("Bird in the Hand", (0x5F04E6E1,), own=("Bird in the Hand (Chapter 5, first mission) gives",),
            before=("Given at the end of Chapter 4 or the start of Chapter 5, just before Bird in the Hand",)),
)
# Missions that send the character to buy clothes. Nobody knows which garments they count, and a player who owned them all
# was stuck there, so "own everything" waits for these.
CLOTHES_SHOPPING = (Mission("Afternoon Delight", (0xF7FABD00,)), Mission("Watch It", (0xD39F75A7,)))


def finished(save: Jsav) -> set[int] | None:
    """The completion records the save holds, or None when they can't be read."""
    try:
        node = save.block(COMPLETION, "script").tree
        for key in PATH:
            node = node.get(key)
        return {int(e.get(K_ID).get("$data"), 16) for e in node}
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def unfinished(save: Jsav, missions: tuple[Mission, ...] = MISSIONS) -> list[Mission]:
    """The ones not finished yet: all of them when the save doesn't say."""
    done = finished(save) or set()
    return [m for m in missions if not done & set(m.done)]


@lru_cache(maxsize=None)
def garments(notes: tuple[str, ...], who: str) -> frozenset[int]:
    return frozenset(h for h, e in gamedata.item_db().items()
                     if e.get("k") == "clothing" and LETTER[who] in e.get("c", "") and e.get("sn", "").startswith(notes)) if notes else frozenset()


def held_back(save: Jsav, who: str) -> dict[int, str]:
    """{garment or gun: the unfinished mission that still has to give or sell it to this character}."""
    who, out = who.lower(), {}
    for m in unfinished(save):
        for h in garments(m.own + m.before, who) | (frozenset(m.guns) if who == "jason" else frozenset()):
            out[h] = m.title
    return out


def shopping_ahead(save: Jsav) -> list[str]:
    """The unfinished missions in which the characters go and buy clothes."""
    return [m.title for m in unfinished(save, CLOTHES_SHOPPING)]


def early(save: Jsav, who: str) -> dict[int, str]:
    """{garment: mission} for the ones a mission gives or sells itself, so owning one before it is done is what gets it
    stuck. (The ones the story gives before a mission may well be there because the game gave them.)"""
    return {h: m.title for m in unfinished(save) for h in garments(m.own, who.lower())}
