# Cars: checked against Save Garage, 11 Dec 2026

Leonida Forge's `car-add` (leonida_forge/cars.py) is our own code. Its rules come from the owner's saves 10 and 11 and
from Save Garage's documented, PS5-tested rules. `tools/check_cars.py` runs the same adds through both tools on one save
and compares the results.

## What the game showed us (saves 10 → 11)

| Finding | Evidence |
|---|---|
| A parked car's row: slot = park = `slotid_vehicle_<spot>`, bits 32, owner 0, property id, `$0x953769aa` true | The game moved the Zorrusso from personal car (bits 2080, owner Jason) into garage `d11302f8` spot 0 |
| Parked cars usually have **no child rows** | 9 of the 13 garage cars in save 11 |
| Garage record = street record's header + part words + plate TLV + end marker | Zorrusso: our conversion of its slot-10 record equals the game's slot-11 record except one word |
| That word (end marker, middle) is not a checksum | Values 3, 7, 0xffffffff, … across 13 saves; any value from the save works (Save Garage, PS5) |
| "Owned now" stat goes true | `ownednow / asterope2_base_spec` false → true |
| Asterope GZ has a **size-4 trunk** | Row `vehicle_trunk_storage_4` under the registered car |
| A `garage_01` can hold a car in spot 1 and another in spot 0 | Property `d11302f8`: Baller in spot 1, Zorrusso added in spot 0 |
| Registering at Pay'n'Spray writes ~15 paint/part rows and makes the car the personal car | Save 11's Asterope GZ (not what `car-add` does: it parks in a garage) |

## Leonida Forge vs Save Garage, same adds on save 10

Banshee, Comet S2, Toros, V-STR, '96 Infernus, Asterope GZ:

| Check | Result |
|---|---|
| Vehicle-row columns other than fresh ids and the garage chosen | **identical** for every car |
| Garage and spot chosen | same order (Save Garage skips a model the save already owns; Leonida Forge adds it) |
| Save Garage reading Leonida Forge's file | no problem; every car: no tracker, no red tag, mod shop and plate editor accept it |
| Leonida Forge health check | clean |

### Deliberate differences

| | Leonida Forge | Save Garage | Why |
|---|---|---|---|
| Child rows | trunk row when the model has one | 5 wear rows (+ trunk from its table) | Game-written parked cars carry no wear rows |
| Build source | 1. a record the game wrote in **your** saves, 2. SaveRift stock (Apache 2.0), 3. Save Garage donor | 1. stock, 2. donor, 3. game configuration (experimental) | The game's own record of the model is the best evidence |
| GUIDs | the console's own counter | the playthrough prefix + 1000 | Matches what the game writes now; both are unique |
| Row position | after the last row of the same garage (the game's rule) | end of the list | Both load (Save Garage PS5-tested; ours: Test J) |

### Bugs the check caught in our first version (fixed)

1. Stock builds carry **tracker** words (Banshee, V-STR). A mod shop refuses a car with a tracker. Now removed.
2. The first free spot could be an **ambient** garage, where the mod shop refuses the car. Now skipped unless `--experimental`.

## Findings to share with Save Garage (if we contribute later)

- The Asterope GZ is **owned in a game-written save** (ours, slot 11). Its catalogue says "never owned" and lists no trunk;
  the game gives it `vehicle_trunk_storage_4`, and a full game record (151 words) exists.

## PS5 status

Not tested on a PS5 yet.

## Removing trackers from cars you own (`trackers --remove`)

Save Garage's rule (PS5-tested twice: a mod shop then accepted the car): take the tracker word out of the car's record
(lengths and CRC worked out again) and the tracker row from under the car, for a car parked in a garage spot with a
record of its own. Leonida Forge also drops a ParentGuids entry left with no child.

On the main save: Baller (standard, word) and Tempesta (advanced, row) taken out; **both whole blocks (inventory and
vehicle records) byte-identical to Save Garage's**. Lucia's Toros (advanced) stays until it is parked in a garage.
All four kinds are handled: standard (`integrated_tracker`), advanced, military, aircraft.
