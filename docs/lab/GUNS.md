# Guns: checked against Save Garage, 11 Dec 2026

`gun-add` and `gun-finish` (leonida_forge/armory.py) are our own code. Their rules come from the owner's saves and from
Save Garage's documented, PS5-tested rules. `tools/check_guns.py` runs the same adds through both tools and compares.

## What the owner's saves showed

| Finding | Evidence |
|---|---|
| Buying a gun's standard kit = kit row (equipped) + factory parts (equipped) + old kit unequipped + a ParentGuids entry, nothing else | Slot 8 → 9: Jason's W-10 got `weaponkit_smg_micro_001` + 7 parts; Tyrone's W-10 lost the mark |
| Standard kits stay at unlock state 14; story/variant kits are 15 | W-10 kit 14 before and after; Tyrone's W-10 15 |
| The compendium lists guns and variant kits, **never standard kits** | 93 weapon entries in two saves, no `_001` kit |
| Stored guns: qty 1, not equipped, attach `ffffffff`, Locations 0, source = InventoryId, flags true/true/false | Every stored gun row of the main save (same as Save Garage's 15 saves) |
| OwnedWeaponsHistory is sorted, entries `{"$data": "0x…"}` | Main save |
| Save Garage's factory recipe for the W-10 = the game's purchase | 7 parts, same slots |

**Reproduction:** `add_kit` on slot 8 gives slot 9's rows exactly (item, slot, equipped flag, parent); the one other
difference is an ammo count changed by play (300 → 299).

## Leonida Forge vs Save Garage

| Test | Guns | Result |
|---|---|---|
| New guns (verified list) | Super400, Diving Knife, DW-9, Longshot, Drifter | **identical**: row, kit, parts, history, compendium, counters |
| New guns (Save Garage's experimental list) | Kozlov Hind, W-14, Shortstraw, EDC Knife, Gorse 425, AZ1200, Mediator | **identical** |
| Finishes | Brainwasher 1922, Russo's 1922 on Jason's Duke 1922 | **identical**: kit rows, unlock 0 → 15, compendium, counters |
| Save Garage reading our file | all of the above | owned, no problem |

### Rules the check made us add

1. Melee variants (Diving/EDC/Bushcraft knife, metal bat) and the homing RPG count in **neither** studied counter.
2. A recipe is trusted only when the recipe **and its kit** were seen in game-written saves (4 kits only ever written
   by another editor are left out), and Save Garage's own tables agree on the kit. Otherwise: `--experimental`.
   Example: the Arras Bullhead (speargun), which Save Garage writes with no kit.
3. Thrown weapons (grenade, sticky bomb, Molotov, flash) are refused for now: they need another slot and an ammo row.

### Deliberate difference

A finish is written **equipped** by default (the game's purchase equips, and Save Garage's PS5 tests found a reward kit
shows only when equipped). `--no-equip` writes it as Save Garage's "variants" does.

## Where added guns appear

In the **car's trunk**, as a bought gun does (Save Garage, PS5 round 4). Take them out of the trunk to carry them.

## PS5 status

Not tested on a PS5 yet.

## Thrown weapons (added 11 Dec 2026)

Written as the game holds Jason's frag grenade and sticky bomb in every save: a weapons-list row at
`slotid_unowned_weapons_0`, carried (Locations = the character, source 0), not in OwnedWeaponsHistory, and an ammo row
(ammo slot `b0117842`, under the character) when the character has none: 5 grenades, 4 sticky bombs, 5 Molotovs.
Compared with Save Garage (Lucia: grenade, sticky bomb, Molotov; Jason: Molotov): ammo rows, history, compendium and
counters identical; rows identical except **DamageModes**, where we write the game's own value from the owner's saves
(frag `705205678`, sticky `3401008213`) and Save Garage writes 0 (which also showed on a PS5). The flash grenade's
recipe was only seen in editor-made saves: `--experimental`.

## Reward and ex-con kits (added 11 Dec 2026)

`gun-finish` with a reward kit (the 65 the game's award catalogue names) writes it the way a pickup holds it: the kit
row under the gun, **equipped** (the kit in use unequipped), unlock state 15, the compendium, and the award id in the
character's AwardIds with count 1. Save Garage's PS5 tests: written this way, the Little Friend W-10 and Lyle's H&L .38
showed in the game (written unequipped they didn't). Compared with Save Garage on Lyle's H&L .38 for both characters:
same kit rows, flags, award ids and unlock state; we place the row beside the gun's other kit (the game's rule from the
owner's saves), Save Garage at the end of the list. The other 63 reward kits are experimental.

## Unlock states of owned things (added 11 Dec 2026)

An owned garment at unlock state 0 isn't shown (13 watches an editor added were missing on a PS5); the game writes
0 → 15 when it hands one out and keeps whatever an edit leaves. Leonida Forge now does that after every garment it
gives, and `unlock-fix` does it for a whole save (owned weapon variants → 15 too). Identical to Save Garage's
`weaponunlocks.apply`: on the main save 4 garments were at 0 (from earlier edits); after "every garment" for both
characters it would have been 41 more.
