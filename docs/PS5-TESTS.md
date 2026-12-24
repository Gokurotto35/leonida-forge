# What's tested on a PS5

Leonida Forge marks every edit with a dot. This page says what is behind each one. All our tests ran on a retail PS5
without a jailbreak, firmware 14.40, GTA VI 1.003.000. The full log is in [lab/PS5-LOG.md](lab/PS5-LOG.md).

## Tested on a PS5

A real PS5 loaded a save with the edit, and it showed in the game.

| Edit | Tested | What we saw |
|---|---|---|
| Bank, filled | 9 Dec 2026 | BuckMe showed the new balance, and a $15 purchase came out of it |
| Health items and ammo, filled | 9 Dec 2026 | Zombix, Adrenaline and ammo full for both characters |
| One item | 8 Dec 2026 | 2 loaded as 2. 9 loaded as 5: the game cuts what is above its limit |
| A parked car's plate | 9 Dec 2026 | ARE LYN on a Tempesta |
| Rims | 9 Dec 2026 | the new rims on the same car |
| Putting on a finish the character owns, fitting an owned light | 9 Dec 2026 | both on Jason's Girardi ES9 |
| Another save slot | 9 Dec 2026 | slot 2 loaded as slot 5 |
| Garments, hair, a tattoo, a new gun part | 11 Dec 2026 | in the wardrobes and wearable, and still there after saving again |
| Every garment in every color | 11 Dec 2026 | 2,121 more garments, shown as owned |

## Writes the same data as Save Garage's PS5-tested edit

We made the same edit with Leonida Forge and with Save Garage on the same save and compared the results
(`tools/check_*.py` do it again any time). Save Garage's makers tested theirs on PS5s. We haven't tried ours on one.

| Edit | How close |
|---|---|
| Adding guns from the main list | the same rows, unlock states, compendium and counters |
| Removing trackers | the same bytes |
| Making an outfit | the same bytes |
| Saving what's worn as an outfit | the same record the game itself writes |

## Not tested on a PS5 yet

These pass every check we have, but no PS5 has loaded them. Send an unedited copy of your save in another slot along
with one of these.

- Adding a car. It matches Save Garage's except that we leave out five wear rows the game never writes for a parked car
- Car parts other than rims
- Getting a garage or another property
- Adding every attachment at once, and putting on a finish the character doesn't own yet
- Guns from the "less sure" list, and thrown weapons
- Clearing an outfit
- Time of day, position, single stats, and removing money the game won't spend

If you test one, please open an issue and say what you saw. Don't attach your save: it holds your PlayStation account ID.
