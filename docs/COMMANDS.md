# Commands

Everything the page does can also be typed, and a few things only work here. Run them from the project's folder:

    python -m leonida_forge COMMAND ...

(In the Windows download that is `python\python.exe -m leonida_forge COMMAND ...`.) `--help` after any command lists its
options. To try them without a save of your own:

    python -m leonida_forge example try.SARC0000

**A save** below is a decrypted save file: `SARC0013` out of the zip you get from decrypting. Commands that edit one write
back into the same file and keep the version before; `-o OUT` writes a new file instead. Names are matched without case,
and quotes go around names with spaces.

## From a zip to a zip

| Command | What it does |
|---|---|
| `prepare IN.zip RECIPE OUT.zip` | A decrypted zip and a list of edits in, the zip to encrypt out, checked on the way. `--slot 5` puts it in another slot |
| `pack IN.zip SAVE OUT.zip` | Puts an edited save file back into its decrypted zip. `--slot 5` too |
| `unpack ENCRYPTED.zip` | Takes the encrypted image out of a zip, for tools that send files as they are |

A **recipe** is a text file with one edit on each line, written like the commands below without the save
([an example](../recipes/example-all-edits.txt)). If one line fails, nothing is written.

    apply SAVE RECIPE --dry-run        # show what it would do
    apply SAVE RECIPE -o OUT

## Editing

| Command | Example |
|---|---|
| `bank SAVE AMOUNT\|max` | `bank my.SARC0013 max`. `--clear-stacks` also removes money the game shows but won't spend |
| `fill SAVE` | Every carried health item and ammo to its limit. `--who Jason`, `--kinds ammo` |
| `item SAVE WHO ITEM AMOUNT` | `item my.SARC0013 Jason Zombix 5` |
| `plate SAVE CAR TEXT` | `plate my.SARC0013 Tempesta "ARE LYN"` (a car parked in a garage) |
| `car-part SAVE CAR SLOT [PART]` | `car-part my.SARC0013 Tempesta rims` lists them, with a name it fits one |
| `car-add SAVE CAR ...` | `car-add my.SARC0013 "Comet S2" --plate "LEO FRG"` |
| `trackers SAVE` | Lists them. `--remove all` or `--remove Baller` |
| `properties SAVE` | What isn't owned. `--give 242f09fb` |
| `gun-add SAVE --who WHO [GUN ...]` | No gun: lists them. `--all` adds every sure one |
| `gun-parts SAVE WHO` | Attachments for the guns that character owns, as many as the game keeps on one |
| `gun-fit SAVE WHO GUN PART` | `gun-fit my.SARC0013 Jason "Girardi ES9" "sight:Standard"` |
| `gun-kit SAVE WHO GUN FINISH` | Puts on a finish the character owns |
| `gun-finish SAVE --who WHO GUN [FINISH ...]` | No finish: lists them. Adds one and puts it on |
| `clothes SAVE WHO [GARMENT ...]` | `--list hat` shows the choices, `--all --every-color` gives everything. Clothes a mission still has to give stay out (`--anyway` adds them) |
| `hair SAVE WHO [STYLE]`, `tattoo SAVE WHO [NAME]` | Without a name: lists them |
| `outfits SAVE`, `outfit-save`, `outfit-copy`, `outfit-clear` | Saved outfits: list, save what's worn or named garments, copy from another save, clear |
| `clock SAVE 09:30`, `position SAVE X Y Z` | When and where the game starts. Not tested on a PS5 |
| `set SAVE PATH VALUE` | Any single value, for example `set my.SARC0013 code/SimpleVariables/GameClockHour 7` |
| `unlock-fix SAVE` | Shows owned garments and finishes that an earlier edit left hidden |
| `repair SAVE` | Takes back what an earlier bulk edit added that can crash the game or get a mission stuck: extra attachments and finishes, and clothes and guns the story still needs |

## Looking

| Command | What it shows |
|---|---|
| `money`, `inventory`, `stats`, `guns`, `vehicles`, `garages`, `wardrobe` | What they say. `--find TEXT` where there is a lot |
| `car-models`, `limits` | The cars that can be added, and the most of each item the game keeps |
| `check SAVE` | The health check: the rules the game keeps when it writes a save |
| `changes OLD NEW` | What differs between two saves, in the game's terms |
| `diff OLD NEW` | The same, field by field |
| `history SAVE`, `undo SAVE` | Versions kept before each overwrite, and going back one |
| `info`, `verify`, `dump`, `get` | The blocks in a save, whether it rebuilds byte for byte, all of it as JSON, one value |
| `names`, `crack` | How many of a save's hashed field names are known, and trying a word list on the others |

A **path** is `code/<block>/<field>/<index>/...`. Each part is a name (`vehicles`), which is hashed for you, or a raw key
(`$0x74b31be3`).

## With a PS5 on the network

`ps5 find` lists the PS5s that answer, with their firmware. `ps5 login` signs this computer in to GarlicSaves, in your
browser. `ps5 pair` pairs with a console through its Data Transfer menu. They need one package:
`pip install -r requirements.txt`. They don't move saves yet: GarlicTransfer does that.

## With Save Garage

If Save Garage is on this computer, `sg list` shows the saves it downloaded, and `sg:latest/SARC0013` works in place of a
save anywhere. They are only read: an edit needs `-o OUT`.

## Settings

| Variable | |
|---|---|
| `LEONIDA_HOME` | The folder for the page's copies, instead of `%LOCALAPPDATA%\LeonidaForge` (or `~/.local/share/leonida-forge`) |
| `LEONIDA_BUILDS` | A folder of your own decrypted saves, to take the builds of cars and guns the game wrote for you |
| `LEONIDA_SAVEGARAGE` | The `engine` folder of a Save Garage copy, to use its tables instead of the ones that come along |
