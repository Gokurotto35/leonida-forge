# Outfits: checked against the game and Save Garage, 11 Dec 2026

`outfits`, `outfit-save`, `outfit-clear` and `outfit-copy` (leonida_forge/outfits.py) are our own code.

## What the game writes when you save an outfit (slots 4 → 5)

| Change | Detail |
|---|---|
| The worn garments are copied into a free outfit slot | Jason's `e251a9c6` (the 9th in the save's order: the game's first choice), same garments, order and wear-states |
| Named "Outfit", flag 0 | WardrobeName `cbe62f7c` |
| The character now wears it | ActiveOutfitSlot and PreferredActiveOutfitSlot → the new slot (Save Garage's editor never changes these) |
| Nothing else | Other changes in those saves came from play (Jason took off his rectangle glasses) |

Our `outfit-save` on slot 4 (with what Jason wore at that moment) gives slot 5's record **byte for byte**, and the
same slot and active outfit.

## Leonida Forge vs Save Garage's outfit editor (main save)

| Test | Result |
|---|---|
| Jason: his clothes + 4 owned, never-worn garments | record **and the whole appearance block** byte-identical; Save Garage's checker: no problem |
| Lucia: her clothes + 3 owned, never-worn garments | identical; no problem |
| Wear-state of never-worn garments (BASE where every garment at that slot is BASE) | matches |

### Rules the check made us add

1. A garment's wardrobe slot is its wardrobe row's, **else the catalogue's**: Lucia wears Thong Bikini Bottoms she has
   no row for, and a second bottom would have clashed.
2. A garment made for one body never goes in the other's outfit: the game keeps **25 of Lucia's story garments in
   Jason's wardrobe**.

### Rules kept from Save Garage's PS5 tests

Never the 6th slot (`a1205245`, never listed); at most 10 saved outfits; one garment per wardrobe slot; no garment a
PS5 showed hiding an outfit or dropped after a load; wear-states only as the save shows them; at most 60 garments;
names only "Outfit" or labels the character's records use.

### Deliberate differences

- New outfits fill `e251a9c6` first (the game's choice), Save Garage fills in the save's order.
- `outfit-save` switches the character into the new outfit, as the game does (`--keep-wearing` to not).
- Only garments the character owns (Save Garage also takes catalogue items and adds them to the wardrobe).

## PS5 status

Not tested on a PS5 yet.
