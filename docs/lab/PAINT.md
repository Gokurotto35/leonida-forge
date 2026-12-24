# Car paint: why there is no paint edit yet (11 Dec 2026)

## What a respray writes (the owner's saves 6 → 7, Lucia's Toros resprayed green)

* The car's record keeps its 176 part words; **15 of them are swapped one for one** (15 out, 15 in).
* None of the 30 words has a known name: not in the item catalogue, not a mod-shop part, not in any of the game's
  factory configurations Save Garage reads, and none of 145,059 names (every identifier in Save Garage and Leonida
  Forge, plus respray/paint/colour names with colour words added) hashes to one.
* Save Garage reached the same point (a Baller ST-D's $90 respray: 10 words out, 9 in, none a shop item; "where the
  colour is stored is not proven, and nothing is offered for it").

So the colour words are per model and per paint area, with no table that maps a word to a colour. Writing guesses
could leave a car with a mix of colours the game never made, or none.

## The experiment that would unlock it (in the game only, no upload)

1. Park one car in a garage. Save (save A).
2. Respray **only the main body** to a plain colour, e.g. pure black. Save (save B).
3. Respray the main body again to a second colour, e.g. pure white. Save (save C).
4. Respray **one other area** (e.g. the rims) to black. Save (save D).
5. Download A–D (one PS5 → PC transfer).

A → B → C shows which word positions belong to the body and how one colour differs from another. C → D shows one
area's word on its own. With two or three models done this way, a colour table can be built, and the edit added with
the usual checks.
