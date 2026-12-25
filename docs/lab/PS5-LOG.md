# PS5 log

What a real PS5 did with saves Leonida Forge made or read. Console: retail PS5, firmware 14.40, no jailbreak.
Game: GTA VI 1.003.000 (PPSA01547). Route: GarlicSaves (decrypt / encrypt) and GarlicTransfer (Data Transfer).

## 8 Dec 2026: the A/B test (reading)

Three saves of the same game, decrypted and compared with `changes`:

| Slot | What was done in game | What `changes` showed |
|---|---|---|
| 0 | "The End of the Road" (downloaded save, as installed) | the baseline |
| 1 | played and saved (weapons bought, barber, driving) | bank -$26,823, 3 pistols, ~60 weapon parts, 178 stats |
| 2 | slot 1, then bought one Zombix for $15 | bank -$15, Jason Zombix 4 -> 5, SPENT ON ZOMBIX 330 -> 345 |

Slot 1 -> 2 is the clean pair: every money and item change matched the purchase exactly, and the rest was time,
distance and position. Learned: the bank mirrors (`moneyownednow`, `moneyownednowbank`) move with the bank; stats
`0xbaf4b822` and `0xd5a6fb7a` are purchases and dollars spent per shop (shop `0xdc73ff17` for the Zombix).

## 8 Dec 2026: the first edits (writing)

All on slot 2, one value each: Jason's Zombix, inventory 1, main list row 362 (slotid_pocket).

| Edit | In the save | After GarlicSaves encrypt -> decrypt | In game | Meaning |
|---|---|---|---|---|
| A | 5 -> 9 | 9 (byte for byte our file) | **5** | the game cuts it to its limit on load |
| C | 5 -> 2 | (not checked) | **2** | an edit under the limit loads as written |

So: no checksum or other check stops an edited JSAV; GarlicSaves packs the edited save back into the chives.dat
container as it is; the game applies its own per-item limits when it loads.

### Mistakes on the way (and how to avoid them)

1. **A zip uploaded as an external save arrives as a zip.** GarlicTransfer's log showed
   `savedata_prospero/PPSA01547/EditA_Zombix9_encrypted.zip size=8388750`: the PS5 stored the zip in the save
   folder and the game ignored it. Upload the raw `sdimg_SAVEDATASARC0002` (exactly 8,388,608 bytes): `unpack`.
2. **CE-120064-3 "nothing to transfer"**: the slot already existed on the PS5. Delete it first.
3. **`[oracle] Invalid API key`** then "connection closed after 0/40 bytes": GarlicTransfer's GarlicSaves key had
   expired. Settings -> Oracle -> "Authorize this installation".
4. **Several decrypt jobs gave the same slot.** A zip with two images (slots 1 and 2) came back as slot 1 every time;
   send one image per job.

## Confirmed on PS5 (9 Dec 2026)

| Test | Slot | Result |
|---|---|---|
| D: bank to the tier max, chives.dat packed with room | 2 | Loads. BuckMe $998,985,000 as predicted; a $15 Zombix took it to $998,984,985 (spendable money is real). Room in chives.dat confirmed |
| H: unedited slot 2 repacked as slot 5 (`pack --slot`) | 5 | Loads, $998,799,284. Slot move confirmed |
| G: E + F + rims (fill, bank, ES9 Duval Signature finish + Brighthour Compact light, Tempesta plate ARE  LYN, rims 7 Spoke Donk) | 6 | Loads. Zombix/Adrenaline/ammo full for both, gun finish and light, plate: all present. Rims no longer Long Split Snowflake (exact name not read in a shop) |

So `fill`, `bank`, `gun-kit`, `gun-fit`, `plate`, `pack --slot` and `car-part` (rims) all work in game. E and F are covered by G.
Test I (clock, position) was skipped: still untested.

What each test changed, on top of the one before: D the bank to $1,985,000, the most this account holds; E every carried
health item and ammo to its limit (13 rows); F Jason's Girardi ES9 to the Duval Signature finish with the Brighthour
Compact light, and the Tempesta's plate to ARE  LYN; G the Tempesta's rims from Long Split Snowflake to 7 Spoke Donk.

Notes from the transfer:
- BuckMe shows "Limit $X" / "Max Balance Reached" near the balance on these saves; it tracked the balance (998.7M, 998.9M), not a fixed cap.
- A Data Transfer upload needs several GarlicSaves key derivations (one per connection). With the free queue above about 50 the console
  gives up (NW-102248-7, NW-102235-3, or "0 items"). Upload when the free queue is short (https://garlicsaves.com/api/v1/stats).
- On the "choose what to transfer" screen, tick User Data and press Start at once: GarlicTransfer's command socket times out after ~5 min.
- The PC's Ethernet must allow inbound TCP 1004-1005 (GarlicTransfer's own rule is Private-only).

## Confirmed on PS5 (11 Dec 2026): Test J, slot 13 (rows.py)

Base slot 12 of the 11 Dec experiments; 40 garments each for Jason and Lucia, Jason's hair Induction Cut,
tattoo Anchor (Colored), W-10 extended mag fitted. Loads; hair, tattoo (on the face/neck zone), garments in both
wardrobes and wearable (Hawaiian Shirt, Eris Elite Windbreaker, Flat Top Aviators, Square Shades...), extended mag
fitted; saved, reloaded, all kept. So rows.insert_row / give_garment / set_hair / give_tattoo / give_gun_part work.

Transfer rule learned: Data Transfer refuses (CE-120064-3 "nothing to transfer") while the PS5 has any save data
for the title, even when the target slot is free (Test H on 9 Dec was the exception). Upload everything for the
title in one transfer, after deleting the title's data; back it up first (PS5 to PC).

## Confirmed on PS5 (11 Dec 2026): every garment in every color, slot 13

2,121 garments on top of Test J's wardrobes (1,271 for Jason, 850 for Lucia): the ones only seen in edited saves before,
mostly more colors of clothes the game has written. Left out: garments a PS5 dropped or hid an outfit for, and 17 at a
wardrobe slot no confirmed garment uses. Loads, and the colors show as owned in the wardrobes and shops (confirmed
24 Dec). The same save had a Police Riot with a military tracker, added with Save Garage's engine: it is there, the
tracker blinks red, and the police that chase it lose the trail.

Two transfers failed that evening with NW-102235-3 at 0%. Both had the `Player` file in them; without it the same save
went through at once, and again an hour later. The game then starts with its default settings, since the settings file
wasn't sent either.

## Confirmed on PS5 (25 Dec 2026): added car, garage, car parts, new finishes, bulk attachments, slot 5

First save sent without GarlicSaves or a Data Transfer: the PS5 (14.40) is jailbroken now, and Garlic SaveMgr
(v2.0.8) downloaded slot 0 and imported the edited copy as a new slot 5 ("Import complete (new)"). SaveMgr's decrypted
download still has the game's own ASAV layer on it and no chives.dat, so Leonida Forge couldn't open it; it was
unwrapped first (`leonida_forge/asav.py` does that now). On import SaveMgr rebuilds that layer from chives.dat.

In one save: Diablo Roofing, a '96 Infernus in Thompson Court Garage (plate LEO FRG), a race wing and hot pink calipers
on a Tempesta, Spangled Vatra on Lucia's BZI Vatra, Little Friend W-10 on Jason's Wortham W-10, 393 attachments (190
Lucia, 203 Jason) and a fill. All of it showed, no crash in the gun shop, and spares (Heavy barrel, Competition trigger,
15-round magazine) could be fitted there. Saved in the game, closed, loaded again: all kept.

Seen on the way: Lucia's Scorpio Nipper .38 has a micro optic marked as fitted beside its Standard slide, and the gun
shop didn't show it. Jason's has the same optic with the Tactical slide. Not checked yet: whether the optic needs that slide.
