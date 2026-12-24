// Small helpers for building the page, and the one control the browser doesn't have: a list you type to search.

export function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "on") for (const [name, f] of Object.entries(v)) el.addEventListener(name, f);
    else if (k === "class") el.className = v;
    else if (k === "value" || k === "checked") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false && k !== ""));
  return el;
}

export const money = (n) => (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US");
export const count = (n, one) => n.toLocaleString("en-US") + " " + one + (n === 1 ? "" : "s");
export const NAME = { lucia: "Lucia", jason: "Jason" };

const HAMMER = "M13 11h6a2 2 0 0 1 2 2v1h20l12 5v4l-12 5H21v1a2 2 0 0 1-2 2h-6a2 2 0 0 1-2-2V13a2 2 0 0 1 2-2z";

export function hammer() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "6 6 52 52");
  svg.setAttribute("aria-hidden", "true");
  const g = document.createElementNS(ns, "g");
  g.setAttribute("transform", "rotate(-42 32 33)");
  g.setAttribute("fill", "#f5842b");
  const handle = document.createElementNS(ns, "rect");
  for (const [k, v] of Object.entries({ x: 28, y: 24, width: 7.5, height: 34, rx: 3 })) handle.setAttribute(k, v);
  const head = document.createElementNS(ns, "path");
  head.setAttribute("d", HAMMER);
  g.append(handle, head);
  svg.append(g);
  return svg;
}

// Which <details> are open, kept while the page redraws after an edit.
const open = new Set();
export function fold(key, summary, ...inside) {
  return h("details", { class: "fold", open: open.has(key), on: { toggle: (e) => (e.target.open ? open.add(key) : open.delete(key)) } },
    h("summary", { "data-focus": key }, summary), h("div", { class: "fold-in" }, inside));
}
export const closeAll = () => open.clear();
export const isOpen = (key) => open.has(key);
export const setOpen = (key, on) => (on ? open.add(key) : open.delete(key));

const chosen = {};                      // which tab of each page is showing
export function tabs(key, choices, draw) {
  const body = h("div");
  const buttons = choices.map(([id, name]) => h("button", { type: "button", role: "tab", "data-focus": key + "/" + id, on: { click: () => show(id) } }, name));
  const show = (id) => {
    chosen[key] = id;
    buttons.forEach((b, i) => b.setAttribute("aria-selected", String(choices[i][0] === id)));
    body.replaceChildren(...[draw(id)].flat(Infinity).filter(Boolean));
  };
  show(choices.some((c) => c[0] === chosen[key]) ? chosen[key] : choices[0][0]);
  return [h("div", { class: "tabs", role: "tablist" }, buttons), body];
}

const plain = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f'’"“”.]/g, "");
let pickers = 0;

// picker({label, options, placeholder, onPick}): options is a list of {id, name, group}, or a function that loads one.
// The element's .picked is the chosen option. onPick(option) runs when one is chosen.
export function picker({ label, options, placeholder = "Type to search", onPick, clearOnPick = false, focusKey, value }) {
  const id = "pick" + ++pickers;
  const SHOWN = 80;
  let all = Array.isArray(options) ? options : null, hits = [], at = -1;
  const list = h("div", { class: "pick-list", id: id + "-list", role: "listbox", "aria-label": label, hidden: true });
  const input = h("input", { type: "text", role: "combobox", "aria-label": label, "aria-expanded": "false", "aria-controls": id + "-list", "aria-autocomplete": "list",
    autocomplete: "off", spellcheck: "false", placeholder, "data-focus": focusKey });
  const box = h("div", { class: "pick" }, input, list);
  box.picked = null;
  if (value) { box.picked = value; input.value = value.name; }

  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); at = -1; };
  const mark = (n) => {
    const els = [...list.querySelectorAll("[role=option]")];
    if (!els.length) return;
    at = (n + els.length) % els.length;
    els.forEach((el, i) => { el.classList.toggle("at", i === at); el.setAttribute("aria-selected", String(i === at)); });
    els[at].scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", els[at].id);
  };
  const pick = (o) => {
    box.picked = o;
    input.value = clearOnPick ? "" : o.name;
    close();
    onPick && onPick(o);
  };
  const draw = (text) => {
    const words = plain(text).split(/\s+/).filter(Boolean);
    hits = all.filter((o) => { const n = plain(o.name + " " + (o.group || "")); return words.every((w) => n.includes(w)); });
    const out = [];
    let group = null;
    hits.slice(0, SHOWN).forEach((o, i) => {
      if (o.group && o.group !== group) out.push(h("div", { class: "pick-group", role: "presentation" }, (group = o.group)));
      out.push(h("div", { role: "option", id: id + "-" + i, "aria-selected": "false",
        on: { mousedown: (e) => { e.preventDefault(); pick(o); }, mousemove: () => at !== i && mark(i) } }, o.name));
    });
    if (hits.length > SHOWN) out.push(h("div", { class: "pick-more" }, (hits.length - SHOWN).toLocaleString("en-US") + " more. Type to narrow it down."));
    if (!hits.length) out.push(h("div", { class: "pick-more" }, all.length ? "Nothing matches that." : "Nothing left to pick."));
    list.replaceChildren(...out);
    at = -1;
  };
  const show = async (text) => {
    if (!all) {
      list.replaceChildren(h("div", { class: "pick-more" }, "Loading the list…"));
      list.hidden = false;
      try { all = await options(); } catch (e) { list.replaceChildren(h("div", { class: "pick-more" }, e.message)); return; }
      if (document.activeElement !== input) return close();
    }
    draw(text);
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };
  input.addEventListener("focus", () => { input.select(); show(""); });
  input.addEventListener("click", () => list.hidden && show(""));
  input.addEventListener("input", () => { box.picked = null; show(input.value); });
  input.addEventListener("blur", () => { close(); if (!box.picked && value) { box.picked = value; input.value = value.name; } });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); list.hidden ? show("") : mark(at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1)); }
    else if (e.key === "Enter") { if (!list.hidden && hits.length && (at >= 0 || hits.length === 1)) { e.preventDefault(); pick(hits[Math.max(at, 0)]); } }
    else if (e.key === "Escape" && !list.hidden) { e.stopPropagation(); close(); }
  });
  return box;
}
