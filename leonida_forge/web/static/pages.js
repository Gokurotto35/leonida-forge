// The editor's pages: what each one shows and the edits it can make.
import { h, money, count, fold, tabs, picker, isOpen, setOpen, NAME } from "./dom.js";
import { get, act, complain, current } from "./app.js";

const TEST = { yes: "Tested on a PS5", same: "Writes the same data as Save Garage's PS5-tested edit", no: "Not tested on a PS5 yet" };
const test = (s, text) => s && s.tested ? h("p", { class: "test test-" + s.tested }, text || s.note || TEST[s.tested]) : null;
const btn = (label, onClick, { key, quiet = true, ...rest } = {}) =>
  h("button", { type: "button", class: "btn" + (quiet ? " btn-quiet" : ""), "data-focus": key, on: { click: (e) => onClick(e.currentTarget) }, ...rest }, label);
// A row whose controls need the full width: they go under the text.
const tall = (lead, ...controls) => h("div", { class: "row" }, h("div", { class: "wide" }, lead), h("div", { class: "wide field" }, controls));
// What's tested on this page, in one place, for pages with many small edits.
const legend = (...lines) => h("div", { class: "legend" }, lines.map(([tested, text]) => h("p", { class: "test test-" + tested }, text)));
const row = (lead, end, extra) => h("div", { class: "row" }, h("div", null, lead), h("div", { class: "row-end" }, end), extra);
const block = (title, lead, ...inside) => h("section", { class: "block" }, h("h2", null, title), lead && h("p", { class: "lead" }, lead), inside);
const people = Object.entries(NAME);

// ------------------------------------------------------------------ quick edits
function quick(d) {
  return h("div", { class: "rows" }, d.rows.map((r) => row(
    [h("h3", null, r.title), h("p", { class: "soft" }, r.detail), test(r)],
    r.left ? btn(r.button, (b) => act(b, r.action, r.args), { quiet: false, key: "quick/" + r.action, "aria-label": r.title, disabled: r.wait }) : h("span", { class: "done" }, "Done"))));
}

// ------------------------------------------------------------------ money and items
function moneyPage(d) {
  const out = [];
  if (d.bank) {
    const input = h("input", { type: "text", inputmode: "numeric", value: d.bank.spendable.toLocaleString("en-US"), "aria-label": "Bank balance in dollars", size: 12, "data-focus": "bank" });
    const send = (b) => act(b, "bank", { amount: input.value });
    const set = btn("Set", send, { quiet: false, key: "bank/set", disabled: true });
    input.addEventListener("input", () => { set.disabled = input.value.replace(/\D/g, "") === String(d.bank.spendable) || !/\d/.test(input.value); });
    input.addEventListener("keydown", (e) => e.key === "Enter" && !set.disabled && send(set));
    const form = h("div", { class: "field" }, input, set, btn("Fill it", (b) => act(b, "bank", { amount: "max" }), { key: "bank/max", disabled: d.bank.spendable === d.bank.most }));
    out.push(row([h("h3", null, "Bank"), h("p", { class: "soft" }, "This account holds " + money(d.bank.most) + " at most. The game drops anything above that."), test(d.status.bank)], form));
    if (d.bank.extra) out.push(row([h("h3", null, money(d.bank.extra) + " the game shows but won't spend"),
      h("p", { class: "soft" }, "An earlier edit added it. It does no harm, and removing it makes the balance in the game match what you can spend."), test({ tested: "no" })],
      btn("Remove it", (b) => act(b, "bank_extra", {}), { key: "bank/extra" })));
  } else out.push(row([h("h3", null, "Bank"), h("p", { class: "soft" }, d.bankError)], null));
  if (d.savings !== null) out.push(row([h("h3", null, "Savings: " + money(d.savings)), h("p", { class: "soft" }, "Leonida Forge can't change this account yet.")], null));

  const low = d.items.some((i) => i.have < i.most);
  const table = (who) => {
    const mine = d.items.filter((i) => i.who === NAME[who]);
    if (!mine.length) return h("p", { class: "soft" }, NAME[who] + " carries nothing we know the limit of.");
    return h("div", { class: "scroll" }, h("table", { class: "items" },
      h("thead", null, h("tr", null, h("th", null, "Item"), h("th", null, "Has"), h("th"))),
      h("tbody", null, mine.map((i) => {
        const key = "item/" + who + "/" + i.item;
        const input = h("input", { type: "number", min: 1, max: i.most, value: i.have, "aria-label": i.name, "data-focus": key });
        const send = (b) => act(b, "item", { who, item: i.item, row: i.row, have: input.value });
        const set = btn("Set", send, { key: key + "/set", disabled: true });
        input.addEventListener("input", () => { set.disabled = input.value === "" || Number(input.value) === i.have; });
        input.addEventListener("keydown", (e) => e.key === "Enter" && !set.disabled && send(set));
        return h("tr", null, h("td", null, i.name), h("td", null, input, h("span", { class: "soft" }, " of " + i.most)), h("td", { class: "n" }, set));
      }))));
  };
  return [h("div", { class: "rows" }, out),
    block("Health items and ammo", "The game cuts anything above the most back down when it loads the save.",
      h("p", { class: "field" }, low ? btn("Fill everything", (b) => act(b, "fill", {}), { quiet: false, key: "fill" }) : h("span", { class: "done" }, "Everything is full"), test(d.status.fill)),
      h("div", { class: "gap-l" }, tabs("items", people, table)))];
}

// ------------------------------------------------------------------ cars
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function carRow(c, d) {
  const key = "car/" + c.key + c.guid;
  const plate = h("input", { type: "text", class: "car-plate", maxlength: 9, value: c.plate, placeholder: "NONE", spellcheck: "false", autocomplete: "off",
    "aria-label": "Plate of the " + c.name, title: c.plateWhy || "Type a new plate", disabled: !!c.plateWhy, "data-focus": key + "/plate" });
  const send = (b) => act(b, "plate", { key: c.key, text: plate.value });
  const save = btn("Save plate", send, { quiet: false, key: key + "/save", hidden: true });
  plate.addEventListener("input", () => { save.hidden = plate.value.trim().toUpperCase().split(/\s+/).join(" ") === c.plate.split(/\s+/).join(" "); });
  plate.addEventListener("keydown", (e) => e.key === "Enter" && !save.hidden && send(save));
  const partsKey = key + "/parts", parts = h("div", { hidden: true });
  const toggle = c.parts && btn("Change parts", () => { setOpen(partsKey, parts.hidden); showParts(); }, { key: partsKey, "aria-expanded": "false" });
  const showParts = async () => {
    parts.hidden = !isOpen(partsKey);
    toggle.setAttribute("aria-expanded", String(!parts.hidden));
    toggle.textContent = parts.hidden ? "Change parts" : "Close parts";
    if (parts.hidden || parts.childElementCount) return;
    parts.append(h("p", { class: "soft" }, "Loading the parts…"));
    try { parts.replaceChildren(partList(c, await get("/api/look", { id: current().id, what: "parts", car: c.key }))); }
    catch (e) { parts.replaceChildren(h("p", { class: "soft" }, e.message)); }
  };
  if (toggle && isOpen(partsKey)) showParts();
  const t = c.tracker;
  return row(h("div", { class: "row-lead" }, plate, h("div", { class: "car-name" }, h("h3", null, c.name),
      t || c.plateWhy ? h("p", { class: "small soft" }, [t && cap(t.kinds.join(", ")) + " tracker.", c.plateWhy].filter(Boolean).join(" ")) : null)),
    [save, t && !t.why && btn("Remove tracker", (b) => act(b, "tracker_remove", { guids: [c.guid] }), { key: key + "/tracker" }), toggle],
    h("div", { class: "wide" }, parts));
}

function partList(c, data) {
  return h("div", { class: "pairs" }, data.slots.map((s) => {
    const now = s.options.find((o) => o.fitted), key = "part/" + c.key + "/" + s.slot;
    const fit = btn("Fit", (b) => act(b, "car_part", { key: c.key, slot: s.slot, part: list.picked.id }), { key: key + "/fit", disabled: true });
    const list = picker({ label: s.name, options: s.options, value: now, focusKey: key, onPick: (o) => { fit.disabled = o.id === now.id; } });
    return [h("span", { class: "label" }, s.name), list, fit];
  }));
}

function addCar(g, d) {
  const key = "add/" + g.id;
  const plate = h("input", { type: "text", class: "car-plate", maxlength: 9, placeholder: d.defaultPlate, spellcheck: "false", autocomplete: "off", "aria-label": "Plate for the new car" });
  const add = btn("Add it", (b) => act(b, "car_add", { model: list.picked.model, garage: g.id, plate: plate.value }), { quiet: false, disabled: true, key: key + "/go" });
  const note = h("p", { class: "small soft wide", role: "status", hidden: true });
  const list = picker({ label: "Car to add to " + g.name, placeholder: "Add a car: search " + d.models.length, options: d.models, focusKey: key, onPick: (m) => { add.disabled = false; note.textContent = m.note; note.hidden = !m.note; } });
  return h("div", { class: "row" }, h("div", { class: "row-lead" }, plate, list), h("div", { class: "row-end" }, h("span", { class: "small soft" }, count(g.free, "free spot")), add), note);
}

function carsPage(d) {
  const owned = d.groups.filter((g) => g.cars.length || g.addable || g.gone);
  const give = (p) => row(h("h3", null, p.name), btn("Get it", (b) => act(b, "property_give", { id: p.id }), { key: "prop/" + p.id, "aria-label": "Get " + p.name }));
  return [
    legend(["yes", "Tested on a PS5: plates and rims"], ["same", TEST.same + ": removing trackers"], ["no", "Not tested on a PS5 yet: adding cars, other parts, and getting a garage"]),
    owned.some((g) => g.addable) ? null : h("p", { class: "soft gap-l" }, "Every garage spot is taken. Get another garage below to add a car."),
    owned.map((g) => h("section", { class: "garage" }, h("div", { class: "garage-head" }, h("h2", null, g.name),
      g.spots !== null && !g.gone && h("span", { class: "small soft" }, g.free ? g.free + " of " + count(g.spots, "spot") + " free" : "full")),
      g.gone && h("p", { class: "soft" }, "The game has no such garage, so you can't get to a car parked in it. An earlier edit put it in this save."),
      h("div", { class: "rows" }, g.cars.map((c) => carRow(c, d)), g.addable && addCar(g, d)))),
    block("Get a garage", "Recorded the way the game records a purchase, for $0.",
      h("div", { class: "rows" }, d.properties.length ? d.properties.map(give) : row(h("p", { class: "soft" }, "You own every garage the game sells."), null)))];
}

// ------------------------------------------------------------------ guns
function gunFold(who, g, d) {
  const key = "gun/" + who + "/" + g.gun;
  const mine = g.finishes.filter((f) => f.owned), rest = g.finishes.filter((f) => !f.owned), on = g.finishes.find((f) => f.on);
  const out = [];
  if (g.finishes.length > 1) {
    const kit = h("select", { "aria-label": "Finish of the " + g.name, "data-focus": key + "/kit" },
      h("optgroup", { label: "Owned" }, mine.map((f) => h("option", { value: f.kit, selected: f.on }, f.name))),
      rest.length && !g.most ? h("optgroup", { label: "Not owned yet" }, rest.map((f) => h("option", { value: f.kit }, f.name))) : null);
    const put = btn("Put it on", (b) => act(b, "gun_finish", { who, gun: g.gun, kit: kit.value }), { key: key + "/put", disabled: true });
    kit.addEventListener("change", () => { put.disabled = !!on && kit.value === on.kit; put.textContent = rest.some((f) => f.kit === kit.value) ? "Add it and put it on" : "Put it on"; });
    if (mine.length > 1 || !g.most) out.push([h("span", { class: "label" }, "Finish"), kit, put]);
  }
  for (const [n, s] of g.slots.entries()) {
    if (s.parts.length < 2) continue;
    const now = s.parts.find((p) => p.on);
    const part = h("select", { "aria-label": s.name + " of the " + g.name, "data-focus": key + "/" + n }, !now && h("option", { value: "" }, "None"), s.parts.map((p) => h("option", { value: p.part, selected: p.on }, p.name)));
    const fit = btn("Fit", (b) => act(b, "gun_fit", { who, gun: g.gun, part: part.value }), { key: key + "/fit" + n, disabled: true });
    part.addEventListener("change", () => { fit.disabled = !part.value || (now && part.value === now.part); });
    out.push([h("span", { class: "label" }, s.name), part, fit]);
  }
  const fixed = g.slots.filter((s) => s.parts.length === 1 && s.parts[0].on && s.name !== "Other part").map((s) => s.name.toLowerCase() + " " + s.parts[0].name);
  return fold(key, [h("h3", null, g.name), h("span", { class: "soft small" }, g.finish)],
    out.length ? h("div", { class: "pairs" }, out) : h("p", { class: "soft" }, "Nothing to change on this one."),
    g.most && rest.length ? h("p", { class: "small soft gap-l" }, "It has " + g.most + " finishes, the most the game keeps on this gun.") : null,
    fixed.length ? h("p", { class: "small soft gap-l" }, "Only one owned: " + fixed.join(", ") + ".") : null);
}

function gunsPage(d) {
  return tabs("guns", people, (who) => {
    const w = d.who[who];
    const adder = (sure) => {
      const options = w.add.filter((g) => g.sure === sure);
      if (!options.length) return null;
      const add = btn("Add it", (b) => act(b, "gun_add", { who, guns: [list.picked.gun], anyway: !sure }), { quiet: false, disabled: true, key: "gunadd/" + sure });
      const list = picker({ label: "Gun to add", placeholder: "Search " + count(options.length, "gun"), options, focusKey: "gunpick/" + sure, onPick: () => { add.disabled = false; } });
      return h("div", { class: "field" }, list, add);
    };
    const sure = adder(true), unsure = adder(false);
    return [
      h("div", { class: "rows" },
        (sure || w.later) && tall([h("h3", null, "Add a gun"), h("p", { class: "soft" }, "It comes with its standard parts. Take it out of your car's trunk." + (w.later ? " " + w.later : "")), test(d.status.gun_add)], sure),
        w.partsMissing ? row([h("h3", null, "Attachments for " + NAME[who] + "'s guns"), h("p", { class: "soft" }, count(w.partsMissing, "attachment") + " to add, as many as the game keeps on a gun. The first one in an empty slot goes on."), test(d.status.gun_parts)],
          btn("Add them", (b) => act(b, "gun_parts", { who }), { quiet: false, key: "gunparts" })) : null),
      block(NAME[who] + "'s guns", "Open one to change its finish or fit other parts.",
        legend(["yes", "Tested on a PS5: a finish " + NAME[who] + " owns, and owned parts"], ["no", "Not tested on a PS5 yet: a finish " + NAME[who] + " doesn't own"]),
        w.guns.length ? h("div", { class: "rows" }, w.guns.map((g) => gunFold(who, g, d))) : h("p", { class: "soft" }, NAME[who] + " has no guns yet.")),
      unsure && h("section", { class: "block" }, fold("unsure/" + who, h("h3", null, "Guns we're less sure about"),
        h("p", { class: "soft" }, "We don't have a copy of these the game itself wrote, so their parts may be wrong."), h("div", { class: "gap-l" }, unsure)))];
  });
}

// ------------------------------------------------------------------ clothes
function clothesPage(d) {
  return tabs("clothes", people, (who) => {
    const w = d.who[who], id = () => current().id;
    const list = (want) => async () => (await get("/api/look", { id: id(), what: "garments", who, want })).options;
    const garmentAdd = btn("Add it", (b) => act(b, "garment_add", { who, id: garment.picked.id }), { disabled: true, key: "garment/go" });
    const garment = picker({ label: "Garment to add", placeholder: "Search " + count(w.missing, "garment"), options: list("missing"), focusKey: "garment", onPick: () => { garmentAdd.disabled = false; } });
    const hairNow = w.hairs.find((x) => x.id === w.hair);
    const hairSet = btn("Change it", (b) => act(b, "hair", { who, id: hair.value }), { disabled: true, key: "hair/go" });
    const hair = h("select", { "aria-label": NAME[who] + "'s hair", "data-focus": "hair", on: { change: () => { hairSet.disabled = hair.value === w.hair; } } },
      !hairNow && h("option", { value: w.hair, selected: true }, "The one in the save"), w.hairs.map((x) => h("option", { value: x.id, selected: x.id === w.hair }, x.name)));
    const inkAdd = btn("Add it", (b) => act(b, "tattoo", { who, id: ink.picked.id }), { disabled: true, key: "ink/go" });
    const ink = picker({ label: "Tattoo to add", placeholder: "Search " + count(w.tattoos.length, "tattoo"), options: w.tattoos, focusKey: "ink", onPick: () => { inkAdd.disabled = false; } });
    return [
      h("div", { class: "rows" },
        row([h("h3", null, "Every garment in every color"), h("p", { class: "soft" }, w.wait || (w.all ? count(w.all, "garment") + " to add. " + NAME[who] + " owns " + w.owned.toLocaleString("en-US") + "." : NAME[who] + " owns everything we can add.") + (w.leftOut ? " " + w.leftOut : "")), test(d.status.clothes_all)],
          w.all || w.wait ? btn("Add them all", (b) => act(b, "clothes_all", { who }), { quiet: false, key: "clothes/all", disabled: !!w.wait }) : h("span", { class: "done" }, "Done")),
        w.missing ? tall([h("h3", null, "One garment"), w.watches ? h("p", { class: "soft" }, "The luxury watches are in this list. Get them in the game first if you want to finish the gang hideouts.") : null, test(d.status.garment_add)], garment, garmentAdd) : null,
        tall([h("h3", null, "Hair"), test(d.status.hair)], hair, hairSet),
        tall([h("h3", null, "Tattoo"), h("p", { class: "soft" }, w.tattoosOn.length ? NAME[who] + " has " + w.tattoosOn.join(", ") + "." : "None yet."), test(d.status.tattoo)], ink, inkAdd)),
      block("Outfits", null, legend(["same", TEST.same + ": saving and making outfits"], ["no", "Not tested on a PS5 yet: clearing one"]),
        h("div", { class: "rows" },
          row([h("h3", null, "Wearing now"), h("p", { class: "soft" }, w.wearing.join(", ") || "Nothing we can name.")],
            w.outfitRoom > 0 && w.wearing.length ? btn("Save as an outfit", (b) => act(b, "outfit_save", { who }), { key: "outfit/save" }) : null),
          w.outfits.map((o) => row([h("h3", null, "Outfit " + o.number + (o.worn ? ", worn now" : "")), h("p", { class: "soft" }, o.garments.join(", "))],
            o.worn ? null : btn("Clear", (b) => act(b, "outfit_clear", { who, number: o.number }), { key: "outfit/" + o.number, "aria-label": "Clear outfit " + o.number }))))),
      w.outfitRoom > 0 ? h("section", { class: "block" }, h("h2", null, "Make an outfit"), outfitMaker(who, list("owned"))) : null];
  });
}

const making = { lucia: [], jason: [] };           // garments picked so far, kept while other edits redraw the page
function outfitMaker(who, options) {
  const chips = h("ul", { class: "chips" });
  const make = btn("Make the outfit", async (b) => { await act(b, "outfit_build", { who, garments: making[who].map((g) => g.id) }); }, { quiet: false, key: "make/go" });
  const clear = btn("Clear the list", () => { making[who] = []; draw(); }, { key: "make/clear" });
  const draw = () => {
    chips.replaceChildren(...making[who].map((g) => h("li", null, g.name, h("button", { type: "button", "aria-label": "Take out " + g.name, on: { click: () => { making[who] = making[who].filter((x) => x !== g); draw(); } } }, "×"))));
    chips.hidden = make.hidden = clear.hidden = !making[who].length;
  };
  const pick = picker({ label: "Garment for the outfit", placeholder: "Search " + NAME[who] + "'s wardrobe", options, clearOnPick: true, focusKey: "make", onPick: (g) => {
    if (!making[who].some((x) => x.id === g.id)) making[who] = [...making[who], g];
    draw();
  } });
  draw();
  return [h("p", { class: "lead" }, "Pick garments " + NAME[who] + " owns, one for each part of the body. Leonida Forge checks they go together."), pick, chips, h("div", { class: "field" }, make, clear)];
}

// ------------------------------------------------------------------ advanced
function advanced(d) {
  const out = [];
  if (d.clock) {
    const time = h("input", { type: "time", value: d.clock, "aria-label": "Time of day", "data-focus": "clock" });
    out.push(row([h("h3", null, "Time of day"), h("p", { class: "soft" }, "The clock when the save loads."), test(d.status.clock)], [time, btn("Set", (b) => act(b, "clock", { time: time.value }), { key: "clock/go" })]));
  }
  if (d.position) {
    const at = d.position.map((v, i) => h("input", { type: "number", step: "any", value: v, "aria-label": "Position " + "xyz"[i], class: "num", "data-focus": "pos" + i }));
    at.forEach((el) => { el.style.width = "118px"; });
    out.push(tall([h("h3", null, "Position on the map"), h("p", { class: "soft" }, "Where the character stands when the save loads: x, y and height."), test(d.status.position)],
      at, btn("Set", (b) => act(b, "position", { x: at[0].value, y: at[1].value, z: at[2].value }), { key: "pos/go" })));
  }
  const text = h("textarea", { rows: 6, "aria-label": "Edits, one on each line", spellcheck: "false", "data-focus": "recipe", placeholder: "bank max\nfill\nitem Jason Zombix 5\nplate Tempesta \"ARE LYN\"\ncar-part Tempesta rims \"Hippo Rims\"" });
  text.value = recipe;
  text.addEventListener("input", () => { recipe = text.value; });
  return [h("div", { class: "rows" }, out),
    block("Run a list of edits", "One edit on each line, the way the command line writes them. If one line fails, none of them is made.", text,
      h("div", { class: "field gap" }, btn("Run them", (b) => act(b, "recipe", { text: text.value }), { quiet: false, key: "recipe/go" }))),
    block("Look inside", "Everything Leonida Forge can read in this save.",
      tabs("inside", [["items", "Items"], ["stats", "Stats"], ["compare", "What changed"], ["blocks", "Blocks"]], (what) => what === "compare" ? comparison() : what === "blocks" ? blockTable() : searchTable(what, d)))];
}
let recipe = "";
const finds = {};

const look = (what, more) => get("/api/look", { id: current().id, what, ...more });
const cells = (heads, rows) => h("div", { class: "scroll" }, h("table", null, h("thead", null, h("tr", null, heads.map((t) => h("th", { class: t[1] }, t[0])))), h("tbody", null, rows)));
const show = (v) => typeof v === "number" ? v.toLocaleString("en-US", { maximumFractionDigits: 3 }) : v === null || v === undefined ? "none" : String(v);

function searchTable(what, d) {
  const body = h("div"), input = h("input", { type: "search", placeholder: what === "items" ? "Search items" : "Search stats, for example money", "aria-label": "Search", value: finds[what] || "", "data-focus": "find/" + what });
  let wait, turn = 0;
  const load = async () => {
    const mine = ++turn;
    finds[what] = input.value;
    try {
      const r = await look(what, { find: input.value });
      if (mine !== turn) return;
      const rows = what === "items" ? r.rows.map((x) => h("tr", null, h("td", null, x.who), h("td", null, x.name), h("td", { class: "n" }, show(x.have)))) : r.rows.map((x) => statRow(x));
      body.replaceChildren(h("p", { class: "small soft gap" }, r.total > r.rows.length ? "Showing " + r.rows.length + " of " + r.total.toLocaleString("en-US") + ". Search to see the others." : count(r.total, "row")),
        cells(what === "items" ? [["Who"], ["Item"], ["Has", "n"]] : [["Stat"], ["Value"], [""]], rows));
    } catch (e) { body.replaceChildren(h("p", null, e.message)); }
  };
  input.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(load, 250); });
  load();
  return [input, what === "stats" ? test(d.status.stat, "Changing a stat isn't tested on a PS5 yet") : null, body];
}

function statRow(x) {
  const input = h("input", { type: "text", value: String(x.value), "aria-label": x.name, "data-focus": "stat/" + x.id });
  const set = btn("Set", (b) => act(b, "stat", { id: x.id, value: input.value }), { disabled: true, key: "stat/" + x.id + "/go" });
  input.addEventListener("input", () => { set.disabled = input.value === String(x.value); });
  input.addEventListener("keydown", (e) => e.key === "Enter" && !set.disabled && act(set, "stat", { id: x.id, value: input.value }));
  return h("tr", null, h("td", null, x.name), h("td", null, input), h("td", null, set));
}

function comparison() {
  const body = h("div", null, h("p", { class: "soft" }, "Comparing…"));
  const with_ = h("select", { "aria-label": "Compare with", on: { change: () => load() } }, h("option", { value: "" }, "the file you opened"));
  const load = async () => {
    try {
      const r = await look("compare", { with: with_.value });
      const part = (title, heads, rows, total) => rows.length ? [h("h3", { class: "gap-l" }, title + (total > rows.length ? " (" + rows.length + " of " + total.toLocaleString("en-US") + ")" : "")), cells(heads, rows)] : null;
      const line = (x) => h("tr", null, x.who !== undefined && h("td", null, x.who), h("td", null, x.name), h("td", { class: "n" }, show(x.old)), h("td", { class: "n" }, show(x.new)));
      const heads = [["Was", "n"], ["Is", "n"]];
      const out = [part("Money", [["What"], ...heads], r.money.map(line), 0), part("Items", [["Who"], ["Item"], ...heads], r.items.map(line), r.itemsTotal),
        part("Stats", [["Stat"], ...heads], r.stats.map(line), r.statsTotal), h("p", { class: "small soft gap-l" }, r.blocks.length ? "Blocks that differ: " + r.blocks.join(", ") : "No difference.")];
      body.replaceChildren(...out.flat(Infinity).filter(Boolean));
    } catch (e) { complain(e); }
  };
  get("/api/start").then((s) => with_.append(...s.saves.filter((x) => x.id !== current().id).map((x) => h("option", { value: x.id }, (x.kind === "demo" ? "Example save" : "Slot " + x.slot + ", " + (x.title || x.file)) + ", opened " + x.opened.replace("T", " ").slice(0, 16))))).catch(() => {});
  load();
  return [h("label", { class: "field" }, "This save against", with_), body];
}

function blockTable() {
  const body = h("div");
  look("blocks").then((r) => body.replaceChildren(cells([["Key"], ["Name"], ["Kind"], ["Bytes", "n"]], r.rows.map((b) => h("tr", null, h("td", null, b.key), h("td", null, b.name), h("td", null, b.kind), h("td", { class: "n" }, show(b.bytes))))))).catch(complain);
  return body;
}

export const SECTIONS = [
  { id: "quick", name: "Quick edits", lead: "One click each. The edit goes into your copy straight away, and you can undo it.", draw: quick },
  { id: "money", name: "Money and items", lead: "Set an exact amount, or fill it to the most the game keeps.", draw: moneyPage },
  { id: "cars", name: "Cars", lead: "Plates, parts, trackers, and new cars for your free garage spots.", draw: carsPage },
  { id: "guns", name: "Guns", lead: "Add guns and attachments, put on another finish, and fit other parts.", draw: gunsPage },
  { id: "clothes", name: "Clothes", lead: "Garments, hair, tattoos and saved outfits.", draw: clothesPage },
  { id: "advanced", name: "Advanced", lead: "For the curious: less tested edits, and a look at the raw contents.", draw: advanced },
];
