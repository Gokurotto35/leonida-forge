# Leonida Forge

**Edit your GTA VI story save from a PS5.** Fill the bank, own every gun and garment, change plates and rims, add cars to
your garages. The PS5 doesn't need a jailbreak.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/quick-edits-dark.png">
  <img src="docs/images/quick-edits.png" alt="Leonida Forge open on the example save. A list of one-click edits: fill the bank, fill health items and ammo, own every garment in every color, own every gun. On the right a license plate that says DEMO, the changes made so far and an undo link.">
</picture>

## Get it

**Windows:** download the Windows zip from the [latest release](../../releases/latest), unpack it and
double-click **Start Leonida Forge**. It opens in your browser. There is nothing to install.

Windows may warn you that it doesn't know the file, because it isn't signed. Choose **More info**, then **Run anyway**.

**macOS, Linux, or Windows with Python 3.10 or newer:** download the code (the green **Code** button, then Download ZIP),
unpack it and run `./start.sh`, or `python -m leonida_forge` on Windows. It needs nothing besides Python.

To look around without a save, press **Try it on an example save**.

## What it can do

| | |
|---|---|
| **Money and items** | Set the bank balance. Fill health items and ammo |
| **Cars** | Change plates and parts, remove trackers, park new cars in free garage spots, get garages |
| **Guns** | Add guns and attachments, change finishes, fit parts |
| **Clothes** | Own every garment in every color, make and save outfits, change hair, add tattoos |
| **Look inside** | Search every item and stat, and see what changed between two saves |

Every edit goes into a copy, is listed, and can be undone. A health check runs after each one and refuses an edit that
would leave the save in a state the game never writes.

Each edit is marked **tested on a PS5**, **writes the same data as Save Garage's PS5-tested edit** or **not tested yet**.
[What's tested, and how](docs/PS5-TESTS.md).

## From the PS5 and back

A PS5 encrypts its saves. Two other free tools handle that: [GarlicTransfer](https://github.com/earthonion/GarlicTransfer)
copies saves between the PS5 and a PC, and GarlicSaves, a service run by volunteers, decrypts and encrypts them.

GarlicTransfer only works while the PS5 has the latest system software and nothing blocks its connection to Sony. If you
keep a PS5 on an older version, it can't copy your saves.

**Off the PS5**

1. Install GarlicTransfer and sign in to GarlicSaves when it asks. The PS5 and the PC need to be on the same network.
2. Under **PS5 to PC**, download **every** GTA VI save, and put a copy of them somewhere safe. This is your way back.
3. Under **Encrypt / Decrypt**, decrypt the slot you want to edit. SARC0013 is slot 13. You get a zip.
4. Open that zip in Leonida Forge.

**Back onto the PS5**

1. Press **Save for PS5** in Leonida Forge. You get a zip.
2. In GarlicTransfer, under **Encrypt / Decrypt**, choose that zip and press **Save & encrypt**.
3. Delete every GTA VI save on the PS5. It refuses the transfer while even one is there, so check your backup first.
4. Under **PC to PS5**, press **Prepare Upload**, then **Select save**. Pick your edited slot and any other slot you want
   back, because once a GTA VI save is on the PS5 it takes no more. Leave out `Player`. Then press **Upload**.
5. On the PS5, go to **Settings, System, System Software, Data Transfer**, pick GarlicTransfer and press **Start** straight
   away. It gives up after about five minutes.
6. Load the save in the game. The game's own settings start at their defaults.

These are the names in GarlicTransfer 0.4.31, from December 2026.

### On a jailbroken PS5

[Garlic SaveMgr](https://github.com/earthonion/garlic-savemgr) runs on the console and does both jobs: no GarlicSaves, no
queue, and any system software it runs on. We used version 2.0.8 on firmware 14.40.

1. In SaveMgr's page (the PS5's address, port 8082), download your GTA VI saves **encrypted** and keep that zip as your
   backup. Then download them **decrypted**, and open that zip in Leonida Forge.
2. Edit, press **Save for PS5**, and unzip what you get.
3. Close the game. In SaveMgr, open **Import** and drop the whole `sdimg_SAVEDATASARC...` folder there. If it asks to
   overwrite a save, cancel and pick a free slot in Leonida Forge to keep both.

## If something goes wrong

| You see | It means | Do this |
|---|---|---|
| CE-120064-3 | The PS5 still has a GTA VI save on it, or Data Transfer runs as another PS5 user | Delete all of them on the PS5, sign in as the user the save belongs to, then start the transfer again |
| NW-102235-3, stuck at 0% | GarlicSaves was too busy, or `Player` was in the upload | Send only save slots, and try again when the queue is short |
| NW-102254-4 or NW-102248-7 | The PS5 gave up waiting for GarlicSaves | Try again when the queue is short |
| TypeError: terminated | GarlicSaves dropped the connection | Look for the file in GarlicTransfer first: it may have arrived anyway |
| [oracle] Invalid API key | GarlicTransfer's sign-in has expired | In its Settings, press **Authorize this installation** |
| It worked, but the save isn't in the game | The zip was sent instead of the encrypted save | Encrypt the zip, then send the file that gives you |

Leonida Forge has a button that tells you how long the GarlicSaves queue is.

## Before you use it

- **Keep your backup.** An edited save can fail to load. The saves you downloaded in the beginning always bring you back.
- **Story mode only.** Leonida Forge can't touch GTA Online, and it never will.
- **Don't share your saves.** They hold your PlayStation account ID. Don't attach one to an issue either.
- **It's at your own risk.** Changing saves may be against Rockstar's or Sony's terms.
- **Nothing is uploaded.** Leonida Forge runs on your computer and only your computer can reach it. The one thing it asks
  the internet is the length of the GarlicSaves queue, and only when you press that button.

## For the curious

- [Commands](docs/COMMANDS.md): everything the page does, and more, from a terminal
- [The save format](docs/FORMAT.md)
- [Lab notes](docs/lab/README.md): how each thing was worked out
- [Contributing](CONTRIBUTING.md)

## Credits

[Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)](https://github.com/NotHGM/save-garage)

Leonida Forge ships Save Garage's game tables (the names of cars, parts, guns and clothes, and the standard builds),
converted to another format, and much of what it knows about these saves was first worked out there. That makes it a
modified version of Save Garage. It is not the official one, and NotHGM doesn't make, check or support it. If it helped
you, you can [support Save Garage](https://savegarage.dev/support).

The PS5 commands follow [GarlicTransfer](https://github.com/earthonion/GarlicTransfer), and opening SaveMgr's saves
follows [Garlic SaveMgr](https://github.com/earthonion/garlic-savemgr), both by earthonion. Some car builds come
from the SaveRift contributors and Neon Tide. The typeface is Barlow by Jeremy Tribby.
[Everything by others, with licenses](third_party/README.md).

Leonida Forge is made by Gokurotto35 and is free software under the [GNU GPL version 3](LICENSE).
[Claude](https://claude.com), Anthropic's AI model, co-wrote the code, the tests and the docs.

Grand Theft Auto and GTA are trademarks of Take-Two Interactive. This is a fan project. Rockstar Games, Take-Two and Sony
have nothing to do with it.
