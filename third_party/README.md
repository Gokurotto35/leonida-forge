# Work by others in Leonida Forge

Leonida Forge is under the GNU GPL version 3 ([LICENSE](../LICENSE)). It includes, or was built from, the work below.

## Save Garage, by NotHGM

Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)

`leonida_forge/data/game/*.json` are Save Garage's game tables: the names of cars, parts, guns, garments, tattoos and
properties, standard car builds, gun recipes, item and stat names. `leonida_forge/data/game/SOURCE.json` says which
version they come from. **They are changed**: only the tables Leonida Forge uses, trimmed to the fields it reads, and
converted from Python to JSON by `tools/build_gamedata.py`.

They are under the GNU GPL version 3 with the additional terms in [save-garage/NOTICE](save-garage/NOTICE), which stay
with them. That makes Leonida Forge a modified version of Save Garage. It is not the official one, and NotHGM doesn't
make, check or support it. None of Save Garage's artwork, icons, name or logo is used.

Much of what Leonida Forge knows about these saves was also first worked out in Save Garage: item limits, how the bank
account works, how cars, guns and outfits are stored. Each module says so where it applies.

Save Garage's own credits are in its [CREDITS.md](https://github.com/NotHGM/save-garage/blob/main/CREDITS.md).

## SaveRift's native vehicle catalog, by the SaveRift contributors

Most of the standard car builds in `leonida_forge/data/game/garagestock.json` (source "native"), through Save Garage's
`engine/garagestock.py`. Copyright 2026 SaveRift contributors, Apache License 2.0
([saverift/LICENSE](saverift/LICENSE)). Published in https://github.com/Joshhooger/HTOS-web. Changed: converted to JSON.

## Neon Tide, by NeonTideVI

The other standard car builds in the same file (source "shared"), through Save Garage. GNU GPL version 3 or later,
https://github.com/NeonTideVI/neon-tide. Changed: converted to JSON.

## GarlicTransfer, by earthonion

`leonida_forge/ps5/` follows GarlicTransfer (https://github.com/earthonion/GarlicTransfer, GPL-3.0): finding a PS5, the
pairing handshake, the record format, and GarlicSaves' sign-in and key service.

## Garlic SaveMgr, by earthonion

`leonida_forge/asav.py` follows `src/CMP/second_layer.c` of Garlic SaveMgr (https://github.com/earthonion/garlic-savemgr,
GPL-3.0): how the game's own container around a save is laid out, and its key and counter. Rewritten in Python, reading only.

## Barlow, by Jeremy Tribby

The typeface in `leonida_forge/web/static/fonts/`, unmodified. Copyright 2017 The Barlow Project Authors
(https://github.com/jpt/barlow), SIL Open Font License 1.1 ([OFL.txt](../leonida_forge/web/static/fonts/OFL.txt)).

## Python

The Windows download includes the official Python for Windows (https://www.python.org), under the PSF License. Its text
is in the download, in `python/LICENSE.txt`.
