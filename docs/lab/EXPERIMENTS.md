# In-game experiments, 10 and 11 December 2026

To learn how the game writes something, do one thing in the game between two saves and compare them. This run made
twelve saves, one action each, on one playthrough. The bank balance falls at every step, which confirms the order.

| Step | Done in the game | Slot | Spent | What changed in the save |
|---|---|---|---|---|
| 0 | nothing (baseline) | 0 | | |
| 1 | bought a sweatshirt | 1 | $67 | one wardrobe row: Slinger Sweatshirt (Light Gray Heather Melange), `2037f9f4` |
| 2 | bought a boot | 2 | $193 | one wardrobe row: Eris Rook 1 High (Brown Camo & Red), `09c19031` |
| 3 | short haircut | 3 | $41 | hair is an item: Layered Flow `4c4ecae2` out, Straight Quiff `c25487c9` in |
| 4 | neck tattoo | 4 | $321 | one row: Spider, `97baf5df`, plus its kit in the character's base look |
| 5 | saved two outfits | 5 | $143 | no item rows; two outfit records in PlayerAppearance `9653b39d` |
| 6 | respray, green | 7 | $427 | 15 of the car's 176 part words swapped, and two rows (see [PAINT.md](PAINT.md)) |
| 7 | bought a hood | 8 | $823 | the part word and the shop row: Filleted Hood `40973c1f` to Carbon Inset Hood `2f5f99b0` |
| 8 | bought a submachine gun's standard kit | 9 | $742 | Wortham W-10: `weaponkit_smg_micro_001` and its seven standard parts (see [GUNS.md](GUNS.md)) |
| 9 | bought its long barrel | 10 | $499 | one row, `weaponmod_smg_micro_barrel_long_01`, fitted; the old barrel unfitted |
| 10 | got a car | 11 | $1,650 | Asterope GZ: a vehicle row, 16 rows under it and a new record (see [CARS.md](CARS.md)) |
| 11 | a stunt jump | 12 | | stats only |

What it settled is in the notes at the top of `leonida_forge/rows.py`, `cars.py`, `armory.py` and `outfits.py`.
