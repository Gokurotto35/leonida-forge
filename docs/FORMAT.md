# GTA VI save format notes

How a PS5 story save is laid out, as far as we know it. Everything here was seen in saves the game wrote.

## Layers

| Layer | What it is | Who handles it |
|---|---|---|
| `sdimg_SAVEDATASARC0000` | Encrypted PS5 save image (fixed size, 8 MiB for a manual slot) | PS5 / GarlicSaves (decrypt, encrypt) |
| `SARC0000` inside it | **ASAV**: the game's own container, LZ4-packed and encrypted | GarlicSaves takes it off. Garlic SaveMgr leaves it on, and `leonida_forge/asav.py` takes it off |
| Decrypted `SARC0000` | **JSAV**: what Leonida Forge reads | this project |

## JSAV (version 3)

```
0x00  "JSAV"
0x04  u32 version            = 3
0x08  u32 code_count         = 38
0x0C  u32 script_count       = 44
0x10  entries[code_count + script_count], 20 bytes:
          u32 hash  u32 ? (=1)  u32 ? (=0)  u32 offset  u32 length
....  8 zero bytes
....  {"CodeSaveBlocks":[\r\n B ,\r\n B ... ],\r\n"ScriptSaveBlocks":[\r\n B ,\r\n ... ]\r\n}
....  zero padding (the file keeps its size)
```

- `offset` is from the start of the file, `length` is the block's JSON size.
- Entries are in file order: all code blocks, then all script blocks.
- There is no checksum over the save: a PS5 loads one that is rebuilt with correct offsets and lengths.

## Blocks

- Code block: `{"$0x7a47cb05": {"$0x<block hash>": <payload>}}`
- Script block: `{"$0x24d043f2": { ... }}`
- Keys are `"$0x%08x"` of the **joaat** hash of the field name **in exact case** (no lower-casing):
  `MasterVersion` = `$0x029bbf82`, `FogOfWar` = `$0x6ac593ca`, `vehicles` = `$0x74b31be3`.
  Names look like C++ members/classes (`saveVersion`, `PlayerCharacter`, `ScriptBankLedger`).
- Numbers are written with fixed text (`930.047974`); we keep the exact text.
- **Objects can repeat a key** (maps written as repeated `"$0x063fa3f2":{"$data":...}`),
  so they must not be read into a plain dict. `rawjson.Obj` keeps every pair.
- `{"$data":"0x..."}` holds hash/ID values; `{"$data":"<uuid>"}` holds GUIDs.

## Money

Not a single number. Cash, bank and savings are inventory items ("currency" boxes) in the
inventory block (`$0xd3f59a5e`), with copies in the stats and a ledger, and the game has its own caps
($1,985,000 for a bank account at its highest tier). An edit has to change all of them together
(`leonida_forge/moneyedit.py`). Save Garage worked this model out first.

## Re-pack size

GarlicSaves packs an edited save back into the slot's `chives.dat` container. When the edit makes the packed save even
slightly bigger than the container, it is stored uncompressed, about three times the size, and PS Plus cloud can't
download it back (CE-100028-1). Save Garage found this. So `package.py` adds zeros after the container before it is
encrypted: the game reads only to the end its header names, and a PS5 loads it.

## Limits and money (what editing needs)

- Item counts have game-side limits that the save doesn't store; the game cuts higher values back on load (PS5-tested:
  Zombix 9 -> 5). `leonida_forge/limits.py` lists the known ones and where each comes from.
- BuckMe: `bank_checking` -> own boxes `0x26457c8e` (15,000), `0x33894998` (85,000), `0x00fc0216` (400,000),
  `0xdb44180c` (1,500,000) -> `currency_cash` rows. Only each box's first row is spent; later rows ("stacks") are only
  shown. Mirrors: stats `moneyownednowbank`, `moneyownednow` per character, and the newest `ScriptBankLedger` checking
  entry (`$0x1e1e8a08`: entry `$0x9d8e7980`, owner `$0x6d0bd92f`, amount `$0xa662d8be`, balance `$0x818f6f6d`), whose
  balance is what BuckMe shows (spendable + stacks).

## Guns, cars, clothes

- An inventory is a tree across its five lists: a row's parent is `ParentGuids[ParentGuidIndices]`, a Guid of a row
  in any list (`leonida_forge/tree.py`).
- Guns: weapons list row -> kits (main list, one equipped: the finish) -> attachments under the base kit (one
  equipped per slot, or none for an optional slot). Slot names are `slotid_weaponmod_<class>_<part>`.
- Cars: vehicles list row (SaveKeys `$0xd65b1f97` = record id) -> wear rows, trunk, a row per bought part at
  `slotid_vmod_<model>_base_<slot>`. Record (`$0x7e56d644`): header (len, 0, 10, 1), model hash at 20, TLV 1 part
  words at 26, TLVs 2-9 (7 = plate, 8 bytes), end marker; CRC-32 of the bytes beside it.
- Clothes: wardrobe list rows at `slotid_wardrobe_*` (EquippedFlags = worn); PlayerAppearance `$0x9653b39d` keeps the
  outfits (31 per character, 11 for the player's saved outfits) and the active outfit slot.
