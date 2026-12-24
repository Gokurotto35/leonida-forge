"""The most of an item a character can carry. The save keeps no such limit: it is the game's own, and the game cuts
anything above it back down when it loads the save.

Sources, in the order they count:
  1. Seen on our own PS5 (Leonida Forge tests): Jason's Zombix set to 9 loaded as 5, and set to 2 loaded as 2
     (8 Dec 2026, title 1.003.000, firmware 14.40). So the cut happens on load, and values under the limit stay.
  2. Save Garage's findings (https://github.com/NotHGM/save-garage, GPL-3.0): the highest quantity the game itself
     wrote for each consumable and the ammo full loads, from its engine/consumables.py, engine/savedit.py and
     engine/ammo.py. Save Garage also saw the game cut 9,999 rounds back to a full load on a PS5.

"tested" says whether a PS5 has shown that limit (by cutting a higher value, or by keeping it), or whether it is
only the highest value the game has been seen to write.
"""

from __future__ import annotations

from dataclasses import dataclass

from .joaat import joaat


@dataclass(frozen=True)
class Limit:
    name: str          # the item database's name (its joaat is the ItemId)
    label: str
    most: int
    tested: bool
    source: str


_LIMITS = [
    # consumables a character carries (slotid_pocket)
    Limit("consumable_pocket_pills_001", "Zombix", 5, True, "Leonida Forge PS5 test: 9 loaded as 5, 2 stayed 2"),
    Limit("consumable_pocket_bullshark_001", "Adrenaline", 3, True, "Save Garage: tested on PS5 (Lucia)"),
    Limit("consumable_pocket_cigarettes_001", "Cigarettes", 40, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_cigars_001", "Macizo Cigar", 3, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_vape_001", "Driip Vape", 2, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_weed_420", "Joint", 1, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_manifestick_001", "Vitality Manifestick", 5, False, "Save Garage: highest game-written row"),
    Limit("consumable_pocket_manifestick_002", "Pure Manifestick", 5, False, "Save Garage: highest game-written row"),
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
    Limit("ammo_launched_rpg", "RPG ammo", 5, False, "Save Garage: highest game-written row"),
    Limit("ammo_launched_spear", "Speargun ammo", 10, False, "Save Garage: highest game-written row"),
    Limit("ammo_special_flare", "Flare gun ammo", 5, False, "Save Garage: highest game-written row"),
    Limit("ammo_launched_grenade", "Grenade launcher ammo", 12, False, "Save Garage: other consoles' saves"),
    Limit("ammo_special_stun", "Coil Shocker charge", 12, False, "Save Garage: other consoles' saves"),
]

BY_ITEM: dict[int, Limit] = {joaat(l.name): l for l in _LIMITS}
# the Speargun's ammo id as Save Garage has it (0x785b097b); joaat("ammo_launched_spear") must agree
assert joaat("ammo_launched_spear") == 0x785B097B


def for_item(item: int) -> Limit | None:
    return BY_ITEM.get(item & 0xFFFFFFFF)


def all_limits() -> list[Limit]:
    return list(_LIMITS)
