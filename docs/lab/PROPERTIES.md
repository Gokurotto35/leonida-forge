# Properties: checked against Save Garage, 11 Dec 2026

`properties` / `properties --give` (leonida_forge/properties.py), and "Get a garage" on the Cars page.
**Experimental: nobody has tested a given property on a PS5 yet** (Save Garage marks it untested too), and none of the
owner's saves shows a purchase, so the rules are Save Garage's, from every save that holds each property.

| What | Rule |
|---|---|
| Rows | property (slotid_property, under property_storage) → each garage container → its garage_0N, consecutive GUIDs at the offsets every save shows |
| ParentGuids | the property and each container |
| Unlock state | the owned state (15; stockyard 14) |
| propertiesowned | +1 for the kinds the game counts |
| Ledger | for a garage Vice City Real Estate sells: the purchase entry, $0, oldest dropped past 100 |

Check on the main save (Ocean Beach garage, 242f09fb, 3bb3ec12): rows, ParentGuids, Items, ledger, unlock states and
the counter **identical** to Save Garage's; Save Garage reads 17 properties, consistent; health check clean.

Never given: impound lots. Experimental only: story-given garages not owned yet (Del Rio Boulevard, Southside Storage:
their missions give them), the GTA+ edition garage, safehouses, garages the game never sells.

Since 1.0.2 the page offers only garages Vice City Real Estate sells, and not the Ocean Beach garage of the check above,
which the game's lists hold but the game doesn't ([why](../PS5-TESTS.md#what-leonida-forge-wont-do-and-why)).
