// The start screen, taking a save to the PS5, help and credits.
import { h, count } from "./dom.js";
import { get, post, sendFile, current, opened, work, complain, say, slotPlate, redraw } from "./app.js";

const GARLIC = "https://github.com/earthonion/GarlicTransfer";
const SAVEMGR = "https://github.com/earthonion/garlic-savemgr";
const link = (href, text) => h("a", { href, target: "_blank", rel: "noopener" }, text);
const steps = (...items) => h("ol", { class: "steps" }, items.map((i) => h("li", null, i)));
const button = (label, onClick, cls = "btn btn-quiet") => h("button", { type: "button", class: cls, on: { click: (e) => onClick(e.currentTarget) } }, label);

// ------------------------------------------------------------------ start
export async function startPage() {
  const s = await get("/api/start");
  const drop = h("section", { class: "plate drop", "aria-label": "Open a save" });
  const input = h("input", { type: "file", id: "file", accept: ".zip,application/zip", tabindex: "-1", on: { change: () => input.files[0] && openFile(input.files[0]) } });
  input.removeAttribute("accept");                      // a bare save file has no extension, so let any file be picked
  const choose = button("Choose a file", () => input.click(), "btn");
  const idle = () => [h("h2", null, "Drop save here"), h("p", null, "The zip you get when you decrypt GTA VI saves. It stays on this computer."), choose, input];
  const openFile = (file, slot) => work(choose, async () => {
    const r = await sendFile(file, slot);
    if (!r.choose) return opened(r);
    drop.replaceChildren(h("h2", null, "Which slot?"), h("p", null, "This zip holds " + count(r.choose.length, "save") + "."),
      h("div", { class: "field" }, r.choose.map((c) => button("Slot " + c.number + (c.title ? ", " + c.title : ""), () => openFile(file, c.sarc), "btn"))), button("Pick another file", () => drop.replaceChildren(...idle()), "link"));
  });
  drop.append(...idle());
  let inside = 0;
  drop.addEventListener("dragenter", () => { inside++; drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => { if (--inside <= 0) { inside = 0; drop.classList.remove("over"); } });
  drop.addEventListener("drop", (e) => {
    inside = 0;
    drop.classList.remove("over");
    if (e.dataTransfer.files.length > 1) return complain(new Error("One file at a time, please."));
    if (e.dataTransfer.files[0]) openFile(e.dataTransfer.files[0]);
  });
  return h("div", { class: "start" },
    h("div", { class: "start-head" }, h("h1", null, "Edit your GTA VI save"),
      h("p", null, "Change money, cars, guns and clothes in a PS5 story save, then put it back. The PS5 doesn't need a jailbreak.")),
    h("div", null, drop, h("p", { class: "after-drop" }, "No save yet? ", button("Try it on an example save", (b) => work(b, async () => opened(await post("/api/demo", {}))), "link"))),
    h("section", { class: "side" }, h("h2", null, "Getting your save off the PS5"),
      steps([h("b", null, "Get GarlicTransfer"), ", a free program that copies saves between a PS5 and a PC: ", link(GARLIC, "its page on GitHub"), "."],
        [h("b", null, "Download all your GTA VI saves"), " with it, and keep them. They're your backup."],
        [h("b", null, "Decrypt the one you want to edit."), " You get a zip."],
        [h("b", null, "Drop that zip here.")]),
      h("p", null, h("a", { href: "#/help" }, "Every step, and what can go wrong"))),
    s.saves.length ? h("section", { class: "recent" }, h("h2", null, "Saves you've opened"), h("div", { class: "rows" }, s.saves.map(recentRow))) : null);
}

function when(iso) {
  const d = new Date(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 864e5);
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return days === 0 ? "today at " + time : days === 1 ? "yesterday at " + time : days < 7 ? days + " days ago" : "on " + d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

function recentRow(s) {
  const end = h("div", { class: "row-end" });
  const calm = () => end.replaceChildren(h("a", { class: "btn", href: "#/save/" + s.id + "/quick" }, "Open"), button("Remove", ask));
  const ask = () => end.replaceChildren(h("span", { class: "small" }, s.changes ? "Delete this copy and its " + count(s.changes, "change") + "?" : "Delete this copy?"),
    button("Delete", (b) => work(b, async () => { await post("/api/forget", { id: s.id }); say("Deleted. The file you opened it from is still where it was."); await redraw(); }), "btn"), button("Keep", calm));
  calm();
  return h("div", { class: "row" }, h("div", { class: "row-lead" }, h("span", { class: "tag" }, s.kind === "demo" ? "DEMO" : s.slot === null ? "SAVE" : "SLOT " + s.slot),
    h("div", null, h("h3", null, s.title || s.file || "Story save"), h("p", { class: "small soft" }, (s.changes ? count(s.changes, "change") : "Not changed") + ", last used " + when(s.used)))), end);
}

// ------------------------------------------------------------------ to the PS5
const toPs5 = (name) => steps(
  [h("b", null, "Encrypt it."), " In GarlicTransfer, open Encrypt / Decrypt, choose ", name ? h("b", null, name) : "the zip Leonida Forge gave you", " and press Save & encrypt. The encrypted save lands in Documents\\GarlicTransfer\\Saves. If it says that file already exists, move the old one somewhere safe first."],
  [h("b", null, "Check your backup."), " You need the saves you downloaded from the PS5 in the beginning, because the next step deletes them from the console."],
  [h("b", null, "Delete every GTA VI save on the PS5."), " It refuses the transfer while even one is there."],
  [h("b", null, "Prepare the upload."), " In GarlicTransfer, open PC to PS5, press Prepare Upload, then Select save. Pick the slot you edited and any other slot you want back: once a GTA VI save is on the PS5, it takes no more. Leave out Player, because every transfer we tried with it failed. Then press Upload."],
  [h("b", null, "Receive it on the PS5."), " Go to Settings, System, System Software, Data Transfer. Pick GarlicTransfer and press Start straight away: it gives up after about 5 minutes."],
  [h("b", null, "Load the save in the game."), " The game's own settings aren't part of the slot, so they start at their defaults."]);

// The short way, for a PS5 with a jailbreak: Garlic SaveMgr runs on the console, so nothing is deleted or queued.
const saveMgrBack = (name) => steps(
  [h("b", null, "Unzip "), h("b", null, name || "the zip Leonida Forge gave you"), h("b", null, "."), " Inside is one folder, named like sdimg_SAVEDATASARC0005."],
  [h("b", null, "Close GTA VI"), " on the PS5."],
  [h("b", null, "Import the folder."), " In SaveMgr's page, pick your PS5 user, open Import and drop the whole folder there: not the zip, and not the files inside it."],
  [h("b", null, "Mind the slot."), " If it asks to overwrite a save, that slot is in use. Cancel, and pick a free slot in Leonida Forge to keep both."],
  [h("b", null, "Load the save in the game"), " from its list. Continue may load the autosave instead."]);

const ERRORS = [
  [["CE-120064-3"], "The PS5 still has a GTA VI save on it, or Data Transfer runs as another PS5 user.", "Delete all of them on the PS5, sign in as the user the save belongs to, then start the transfer again."],
  [["NW-102235-3,", " stuck at 0%"], "GarlicSaves was too busy, or Player was in the upload.", "Send only save slots, and try again when the queue is short."],
  [["NW-102254-4", " or ", "NW-102248-7"], "The PS5 gave up waiting for GarlicSaves.", "Try again when the queue is short."],
  [["TypeError: terminated"], "GarlicSaves dropped the connection.", "Look for the file in GarlicTransfer first: it may have arrived anyway. If not, try again."],
  [["[oracle] Invalid API key"], "GarlicTransfer's sign-in has expired.", "In its Settings, press Authorize this installation."],
  [["The transfer worked but", " the save isn't in the game"], "The zip was sent instead of the encrypted save.", "Encrypt the zip, then send the file that gives you."],
];
const errorTable = () => h("div", { class: "scroll" }, h("table", null, h("thead", null, h("tr", null, ["You see", "It means", "Do this"].map((t) => h("th", null, t)))),
  h("tbody", null, ERRORS.map((e) => h("tr", null, h("td", null, h("b", null, e[0].map((t) => /^[A-Z]{2}-/.test(t) ? h("span", { class: "code" }, t) : t))), h("td", null, e[1]), h("td", null, e[2]))))));

function queue() {
  const answer = h("span", null);
  return h("div", { class: "field" }, button("Check the GarlicSaves queue", (b) => work(b, async () => {
    const q = await get("/api/queue"), n = q.free_queued;
    answer.textContent = q.free_queue_closed ? "The free queue is closed right now. Try again later." : typeof n !== "number" ? "GarlicSaves is up."
      : n.toLocaleString("en-US") + " waiting in the free queue. " + (n <= 50 ? "Good time to go." : "Better to wait until it's under 50.");
  })), answer);
}

export async function sendPage() {
  const s = current();
  document.title = "Save for PS5 - Leonida Forge";
  const back = h("p", null, h("a", { href: "#/save/" + s.id + "/quick" }, "Back to editing"));
  if (s.kind === "demo") return h("div", { class: "read" }, back, h("h1", null, "This one stays here"), h("p", null, "The example save is made up, so there is nothing to send to a PS5."),
    h("p", null, h("a", { class: "btn", href: "#/" }, "Open your own save")));
  const bad = s.findings.filter((f) => f.severity === "error");
  const slot = s.kind === "zip" ? h("select", { id: "slot" }, Array.from({ length: 15 }, (_, i) => h("option", { value: i, selected: i === s.slot }, "Slot " + i + (i === s.slot ? " (where it was)" : "")))) : null;
  const guide = h("section");
  const showGuide = (name) => guide.replaceChildren(h("h2", null, "Put it on your PS5"), toPs5(name), queue(),
    h("h2", null, "On a jailbroken PS5"), h("p", null, "With ", link(SAVEMGR, "Garlic SaveMgr"), " on the console you can skip all of that."), saveMgrBack(name),
    h("h2", null, "If something goes wrong"), errorTable());
  const save = button("Save the file", (b) => work(b, async () => {
    const f = await post("/api/export", { id: s.id, slot: slot ? Number(slot.value) : null });
    const a = h("a", { href: URL.createObjectURL(f.blob), download: f.name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    say(f.name + " is in your downloads.");
    showGuide(f.name);
  }), "btn btn-final");
  showGuide("");
  return h("div", { class: "read" }, back, h("h1", null, "Save for PS5"),
    h("div", { class: "send-top" }, slotPlate(s, s.changeList.length ? count(s.changeList.length, "change") : "Not changed yet"),
      h("div", null, slot && h("p", null, h("label", { class: "label", for: "slot" }, "Save slot"), slot),
        slot && h("p", { class: "small soft" }, "Another slot lets you send the old save along and keep both."), h("p", null, save))),
    bad.length ? h("div", { class: "note" }, h("p", null, h("b", null, "The check found " + count(bad.length, "problem") + ", so this save may not load.")), bad.map((f) => h("p", null, f.text))) : null,
    guide);
}

// ------------------------------------------------------------------ help and credits
export async function helpPage() {
  const s = await get("/api/start");
  return h("div", { class: "read" }, h("h1", null, "Help"),
    h("p", null, "Leonida Forge edits GTA VI story saves from a PS5. A PS5 keeps its saves encrypted, so getting one out and back in takes two other tools: GarlicTransfer copies it, and GarlicSaves, a free service run by volunteers, decrypts and encrypts it."),
    h("p", null, "GarlicTransfer only works while the PS5 has the latest system software and nothing blocks its connection to Sony. If you keep a PS5 on an older version, it can't copy your saves."),
    h("h2", null, "Get your save off the PS5"),
    steps([h("b", null, "Install GarlicTransfer"), " from ", link(GARLIC, "its page on GitHub"), " and sign in to GarlicSaves when it asks. Your PS5 and PC need to be on the same network."],
      [h("b", null, "Download every GTA VI save"), " under PS5 to PC, not only the one you want to edit. Put a copy of them somewhere safe: this is your way back if anything goes wrong."],
      [h("b", null, "Decrypt your slot"), " under Encrypt / Decrypt. The slots are named SARC0000 to SARC0014, so SARC0013 is slot 13. You get a zip."],
      [h("b", null, "Open that zip"), " in Leonida Forge."]),
    h("p", { class: "small soft" }, "These are the names in GarlicTransfer 0.4.31, from December 2026. A newer version may call them something else."),
    h("h2", null, "Put it back"), toPs5(""), queue(),
    h("h2", null, "If your PS5 is jailbroken"),
    h("p", null, link(SAVEMGR, "Garlic SaveMgr"), " runs on the PS5 itself and does both jobs, without GarlicSaves, a queue or the latest system software. We used version 2.0.8 on firmware 14.40."),
    steps([h("b", null, "Load SaveMgr"), " on the PS5 and open its page in your PC's browser: the PS5's address, then :8082."],
      [h("b", null, "Keep a backup."), " Select your GTA VI saves, download them encrypted, and put that zip somewhere safe."],
      [h("b", null, "Download them decrypted."), " Open that zip in Leonida Forge and pick the slot. Saves made in the game are in it; the autosave isn't."]),
    h("p", null, "Then edit, press Save for PS5, and:"), saveMgrBack(""),
    h("h2", null, "If something goes wrong"), errorTable(),
    h("h2", null, "What the dots mean"),
    h("dl", { class: "dots" }, h("dt", { class: "test test-yes" }, "Tested on a PS5"), h("dd", null, "A real PS5 loaded a save with this edit, and it showed in the game."),
      h("dt", { class: "test test-same" }, "Writes the same data as Save Garage's PS5-tested edit"), h("dd", null, "We compared the result with Save Garage's, which its makers tested on PS5s. We haven't tried ours on one."),
      h("dt", { class: "test test-no" }, "Not tested on a PS5 yet"), h("dd", null, "It passes every check we have, but nobody has loaded it. Send an unedited copy in another slot along with it.")),
    h("h2", null, "Good to know"),
    h("ul", null, h("li", null, "Story mode only. It can't touch GTA Online, and it never will."), h("li", null, "Your saves hold your PlayStation account ID. Don't post them anywhere."),
      h("li", null, "Leonida Forge never changes the file you open. Its copies are in ", h("b", null, s.folder), "."), h("li", null, "Nothing is sent anywhere. The only thing it ever asks the internet is how long the GarlicSaves queue is, and only when you press that button.")));
}

export async function creditsPage() {
  const s = await get("/api/start");
  return h("div", { class: "read" }, h("h1", null, "Credits"),
    h("p", null, "Leonida Forge " + s.version + " is made by Gokurotto35. It's free software under the GNU General Public License, version 3."),
    h("p", null, link("https://claude.com", "Claude"), ", Anthropic's AI model, co-wrote the code, the tests and the docs."),
    h("h2", null, "Save Garage"),
    h("p", null, link("https://github.com/NotHGM/save-garage", "Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)")),
    h("p", null, "The names of cars, parts, guns and clothes, the standard builds, and much of what is known about these saves come from Save Garage: Leonida Forge ships its game tables (" + s.tables + "), converted to another format. That makes it a modified version of Save Garage, not the official one. NotHGM doesn't make, check or support it."),
    h("p", null, "If it helped you, you can ", link("https://savegarage.dev/support", "support Save Garage"), "."),
    h("h2", null, "GarlicTransfer and GarlicSaves"),
    h("p", null, "The PS5 commands follow ", link(GARLIC, "GarlicTransfer by earthonion"), " (GPL-3.0). GarlicSaves decrypts and encrypts the saves."),
    h("p", null, "Opening saves from ", link(SAVEMGR, "Garlic SaveMgr, also by earthonion"), ", follows its source (GPL-3.0)."),
    h("h2", null, "SaveRift and Neon Tide"),
    h("p", null, "Some of the standard car builds in Save Garage's tables come from SaveRift (Apache-2.0) and Neon Tide (GPL-3.0-or-later)."),
    h("h2", null, "Typeface"),
    h("p", null, link("https://github.com/jpt/barlow", "Barlow"), " by Jeremy Tribby, under the SIL Open Font License 1.1."),
    h("h2", null, "Not affiliated"),
    h("p", null, "Grand Theft Auto and GTA are trademarks of Take-Two Interactive. This is a fan project. Rockstar Games, Take-Two and Sony have nothing to do with it."));
}
