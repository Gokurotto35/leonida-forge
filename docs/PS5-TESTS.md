# What's tested on a PS5

Leonida Forge marks every edit with a dot. This page says what is behind each one. All our tests ran on one
retail PS5, firmware 14.40, GTA VI 1.003.000. Up to 11 December it had no jailbreak and the saves went through
GarlicTransfer. Since 25 December it has one, and they go through Garlic SaveMgr. The full log is in [lab/PS5-LOG.md](lab/PS5-LOG.md).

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
| That same save, played on | 11 to 25 Dec 2026 | still fine after two weeks |
| Adding a car | 25 Dec 2026 | a '96 Infernus with the plate LEO FRG, in its garage and driven out |
| Getting a garage | 25 Dec 2026 | Diablo Roofing on the map as owned, and it works |
| A spoiler and brake calipers | 25 Dec 2026 | a race wing and hot pink calipers on a Tempesta |
| A finish the character didn't own yet | 25 Dec 2026 | Spangled Vatra for Lucia, Little Friend W-10 for Jason |
| Every attachment the game has room for, on all their guns | 25 Dec 2026 | 393 added. The gun shop opens the guns, and the spare parts can be fitted there |

The five edits of 25 December were in one save, and were all still there after saving in the game and loading again.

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

- Car parts other than rims, spoilers and brake calipers. They are written the same way
- The repairs in Quick edits. They write the same bytes as Save Garage's own, except where attachments come off
- Guns from the "less sure" list, and thrown weapons
- Clearing an outfit
- Time of day, position, single stats, and removing money the game won't spend

If you test one, please open an issue and say what you saw. Don't attach your save: it holds your PlayStation account ID.

## What Leonida Forge won't do, and why

Players of other editors ran into these. Save Garage's makers collected the reports and worked out the causes.

| It won't | Because |
|---|---|
| Give clothes a mission still has to give | Players who owned them early got stuck. In Bird in the Hand the wardrobe showed only "Exit" |
| Give every garment while Afternoon Delight or Watch It is ahead | Those send you to buy clothes, and a player who owned them all couldn't go on |
| Give Jason a longarm before Gear Up | The mission wants him to buy one, and the shop had none left to sell |
| Put more on a gun than the game does: 34 attachments, 5 of them for one slot, and 3 finishes (more on ten guns) | Games crashed |
| Add luxury watches in bulk | A gang hideout may never count as finished if you own its watch first |
| Add body armor vests | The game keeps one. With more, a vest bought in a color turned black again |
| Offer homes from the story | Having them early made every home show as the current one, and the hotel's valet stopped |
| Offer garages that a mission gives | We don't know what the mission does when you already have its garage |
| Offer "Ocean Beach garage" | It's in the game's lists but not in the game, so a car parked there can't be reached |
