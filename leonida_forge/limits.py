"""The most of an item a character can carry. The save keeps no such limit: it is the game's own, and the game cuts
anything above it back down when it loads the save.

Sources, in the order they count:
  1. Seen on our own PS5 (Leonida Forge tests): Jason's Zombix set to 9 loaded as 5, and set to 2 loaded as 2
     (8 Dec 2026, title 1.003.000, firmware 14.40). So the cut happens on load, and values under the limit stay.
  2. Save Garage's findings (https://github.com/NotHGM/save-garage, GPL-3.0), from its engine/consumables.py,
     engine/savedit.py and engine/ammo.py: what a PS5 kept after far too many were written (99 of a consumable, 9,999
     rounds), and where nobody has tried that, the highest quantity the game itself wrote. Its 1.69.0 measured vapes,
     joints, Manifesticks, Coke Baggies and the special ammo (its GitHub issue #617, by StackTheFennec).

"tested" says whether a PS5 has shown that limit (by cutting a higher value, or by keeping it), or whether it is
only the highest value the game has been seen to write.
"""

from __future__ import annotations

from dataclasses import dataclass

from .joaat import joaat


@dataclass(frozen=True)
class Limit:
    name: str          # the item database's name (its joaat is the ItemId), "" where nobody knows it
    label: str
    most: int
    tested: bool
    source: str
    known_id: int = 0  # the ItemId itself, for an item without a name

    @property
    def item(self) -> int:
        return self.known_id or joaat(self.name)


_LIMITS = [
    # consumables a character carries (slotid_pocket)
    Limit("consumable_pocket_pills_001", "Zombix", 5, True, "Leonida Forge PS5 test: 9 loaded as 5, 2 stayed 2"),
    Limit("consumable_pocket_bullshark_001", "Adrenaline", 3, True, "Save Garage: tested on PS5 (Lucia)"),
    Limit("consumable_pocket_cigarettes_001", "Cigarettes", 40, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_cigars_001", "Macizo Cigar", 3, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_vape_001", "Driip Vape", 3, True, "Save Garage: a PS5 kept 3 of 99"),
    Limit("consumable_pocket_weed_420", "Joint", 3, True, "Save Garage: a PS5 kept 3 of 99"),
    Limit("consumable_pocket_manifestick_001", "Vitality Manifestick", 10, True, "Save Garage: a PS5 kept 10 of 99"),
    Limit("consumable_pocket_manifestick_002", "Pure Manifestick", 10, True, "Save Garage: a PS5 kept 10 of 99"),
    Limit("", "Coke Baggie", 5, True, "Save Garage: a PS5 kept 5 of 99", 0x86C4F67D),
    # ammo full loads (slotid_ammo); Save Garage saw a PS5 cut 9,999 rounds back to these
    Limit("ammo_pistol", "Pistol ammo", 100, True, "Save Garage: full load, PS5 cut 9,999 back"),
    Limit("ammo_revolver", "Revolver ammo", 100, True, "Save Garage: full load"),
    Limit("ammo_shotgun", "Shotgun ammo", 100, True, "Save Garage: full load"),
    Limit("ammo_smg", "SMG ammo", 300, True, "Save Garage: full load"),
    Limit("ammo_rifle", "Assault rifle ammo", 300, True, "Save Garage: full load"),
    Limit("ammo_marksman", "Tactical rifle ammo", 120, True, "Save Garage: full load"),
    Limit("ammo_sniper", "Sniper rifle ammo", 80, True, "Save Garage: full load"),
    Limit("ammo_mg", "Machine gun ammo", 200, True, "Save Garage: full load"),
    Limit("ammo_minigun", "Minigun ammo", 300, True, "Save Garage: full load"),
    Limit("ammo_sporting", "Small game rifle ammo", 200, True, "Save Garage: full load"),
    Limit("ammo_launched_rpg", "RPG ammo", 5, True, "Save Garage: a PS5 cut 9,999 back"),
    Limit("ammo_launched_spear", "Speargun ammo", 10, True, "Save Garage: a PS5 cut 9,999 back"),
    Limit("ammo_special_flare", "Flare gun ammo", 6, True, "Save Garage: a PS5 cut 9,999 back"),
    Limit("ammo_launched_grenade", "Grenade launcher ammo", 12, True, "Save Garage: a PS5 cut 9,999 back"),
    Limit("ammo_special_stun", "Coil Shocker charge", 12, True, "Save Garage: a PS5 cut 9,999 back"),
    # the rounds some missions hand out
    Limit("ammo_pistol_rubber", "Rubber pistol ammo", 100, False, "Save Garage: the item catalogue's limit"),
    Limit("ammo_rifle_rubber", "Rubber assault rifle ammo", 300, False, "Save Garage: the item catalogue's limit"),
    Limit("ammo_sniper_non_lethal", "Non-lethal sniper rifle ammo", 80, False, "Save Garage: the item catalogue's limit"),
]

BY_ITEM: dict[int, Limit] = {l.item: l for l in _LIMITS}
# the Speargun's ammo id as Save Garage has it (0x785b097b); joaat("ammo_launched_spear") must agree
assert joaat("ammo_launched_spear") == 0x785B097B


def for_item(item: int) -> Limit | None:
    return BY_ITEM.get(item & 0xFFFFFFFF)


def all_limits() -> list[Limit]:
    return list(_LIMITS)
