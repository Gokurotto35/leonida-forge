// Start-up, addresses, talking to the local server, and the frame around every page.
import { h, hammer, count, closeAll } from "./dom.js";
import { SECTIONS } from "./pages.js";
import { startPage, sendPage, helpPage, creditsPage } from "./guide.js";

const TOKEN = document.querySelector("meta[name=token]").content;
const main = document.getElementById("main");
const noticeBox = document.getElementById("notice");
let save = null, busy = false, drawing = 0;

// ------------------------------------------------------------------ the server
async function call(path, options) {
  let r;
  try { r = await fetch(path, options); }
  catch { throw new Error("Leonida Forge isn't running any more. Start it again, then reload this page."); }
  if (r.headers.get("X-File-Name")) return { name: decodeURIComponent(r.headers.get("X-File-Name")), blob: await r.blob() };
  let data;
  try { data = await r.json(); } catch { data = { error: "Leonida Forge gave an answer this page can't read. Reload it." }; }
  if (!r.ok) throw Object.assign(new Error(data.error || "That didn't work."), { status: r.status });
  return data;
}
export const get = (path, params = {}) => call(path + "?" + new URLSearchParams(params));
export const post = (path, body) => call(path, { method: "POST", headers: { "X-Token": TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const sendFile = (file, slot) => call("/api/open?" + new URLSearchParams({ name: file.name, ...(slot ? { slot } : {}) }),
  { method: "POST", headers: { "X-Token": TOKEN, "Content-Type": "application/octet-stream" }, body: file });
export const current = () => save;
export const go = (where) => { location.hash === "#" + where ? route() : (location.hash = where); };

// ------------------------------------------------------------------ messages
let timer;
export function say(text, action) {
  clearTimeout(timer);
  noticeBox.replaceChildren(h("div", { class: "notice" }, h("span", null, text), action));
  timer = setTimeout(() => noticeBox.replaceChildren(), 7000);
}
export function complain(e) {
  clearTimeout(timer);
  noticeBox.replaceChildren(h("div", { class: "notice notice-bad", role: "alert" }, h("span", null, e.message || String(e)),
    e.status === 403 ? h("button", { type: "button", on: { click: () => location.reload() } }, "Reload")
      : h("button", { type: "button", on: { click: () => noticeBox.replaceChildren() } }, "Close")));
}

// ------------------------------------------------------------------ doing one thing at a time
export async function work(button, task) {
  if (busy) return;
  busy = true;
  const label = button && button.textContent;
  const slow = setTimeout(() => { if (button) button.textContent = "Working…"; }, 350);
  if (button) button.setAttribute("aria-busy", "true");
  try { return await task(); }
  catch (e) { complain(e); }
  finally {
    clearTimeout(slow);
    busy = false;
    if (button) { button.removeAttribute("aria-busy"); button.textContent = label; }
  }
}
export const act = (button, action, args) => work(button, async () => {
  const r = await post("/api/do", { id: save.id, action, args });
  save = r.save;
  if (r.change) say(r.change.what, h("button", { type: "button", on: { click: (e) => undo(e.target) } }, "Undo"));
  else say("It's already like that, so nothing changed.");
  await redraw();
});
const undo = (button) => work(button, async () => {
  const r = await post("/api/undo", { id: save.id });
  save = r.save;
  say("Undone: " + r.undone.what);
  await redraw();
});

// ------------------------------------------------------------------ the save's plate and the side panel
export function slotPlate(s, line) {
  return h("div", { class: "plate slot-plate" }, h("span", { class: "plate-line" }, s.title || s.file || "Story save"),
    h("span", { class: "plate-big" }, s.kind === "demo" ? ["DEMO", hammer()] : s.slot === null ? ["SAVE", hammer()] : ["SLOT", hammer(), String(s.slot)]),
    h("span", { class: "plate-line soft" }, line));
}

function panel() {
  const list = [...save.changeList].reverse();
  const [errors, warnings, notes] = ["error", "warn", "info"].map((s) => save.findings.filter((f) => f.severity === s));
  const startOver = h("button", { class: "link small", type: "button", on: { click: () => {
    startOver.replaceWith(h("div", { class: "small" }, h("p", null, "Drop all " + count(list.length, "change") + " and go back to the file you opened?"),
      h("div", { class: "field" }, h("button", { class: "btn", type: "button", on: { click: (e) => work(e.target, async () => {
        save = (await post("/api/start-over", { id: save.id })).save; say("Back to the file you opened."); await redraw();
      }) } }, "Start over"), h("button", { class: "btn btn-quiet", type: "button", on: { click: () => redraw() } }, "Keep them"))));
  } } }, "Start over");
  return h("aside", { class: "panel", "aria-label": "Your edited copy" },
    slotPlate(save, list.length ? count(list.length, "change") : "Not changed yet"),
    h("section", null,
      h("div", { class: "panel-head" }, h("h2", null, "Changes"),
        save.canUndo && h("button", { class: "link small", type: "button", "data-focus": "undo", on: { click: (e) => undo(e.target) } }, "Undo last")),
      list.length ? h("ol", { class: "changes" }, list.map((c) => h("li", null, c.what,
        c.lines.length ? h("details", null, h("summary", null, "Details"), h("ul", null, c.lines.map((l) => h("li", null, l)))) : null)))
        : h("p", { class: "small soft" }, "Every edit is listed here, and you can undo it.")),
    h("div", { class: "check" + (errors.length ? " check-bad" : "") },
      errors.length ? [h("p", null, "The check found " + count(errors.length, "problem") + ". This save may not load."), h("ul", null, errors.map((f) => h("li", null, f.text)))]
        : warnings.length ? [h("p", null, "Checked. Look at this before you send it to the PS5:"), h("ul", null, warnings.map((f) => h("li", null, f.text)))]
        : h("p", null, "Checked: nothing wrong."),
      notes.length ? h("details", { class: "small soft" }, h("summary", null, count(notes.length, "note")), notes.map((f) => h("p", null, f.text))) : null),
    save.kind === "demo"
      ? h("div", null, h("p", { class: "small" }, "This is a made-up save to try things on. It can't go to a PS5."), h("p", { class: "gap" }, h("a", { class: "btn btn-quiet", href: "#/" }, "Open your own save")))
      : h("a", { class: "btn btn-final", href: "#/save/" + save.id + "/send" }, "Save for PS5"),
    h("div", { class: "small soft" }, h("p", null, "Edits go into a copy. The file you opened never changes."), list.length ? startOver : null));
}

// ------------------------------------------------------------------ pages
async function editorPage(name) {
  const section = SECTIONS.find((s) => s.id === name) || SECTIONS[0];
  const data = await get("/api/section", { id: save.id, name: section.id });
  document.title = section.name + " - Leonida Forge";
  return h("div", { class: "desk" },
    h("nav", { class: "menu", "aria-label": "What to edit" }, SECTIONS.map((s) => h("a", { href: "#/save/" + save.id + "/" + s.id, "aria-current": s === section && "page" }, s.name))),
    h("div", { class: "page" }, h("h1", null, section.name), h("p", { class: "lead" }, section.lead), section.draw(data)),
    panel());
}

async function build() {
  const [page, id, section] = location.hash.replace(/^#\/?/, "").split("/");
  if (page === "save" && id) {
    if (!save || save.id !== id) save = await get("/api/save", { id });
    return section === "send" ? sendPage() : editorPage(section);
  }
  document.title = page === "help" ? "Help - Leonida Forge" : page === "credits" ? "Credits - Leonida Forge" : "Leonida Forge";
  return page === "help" ? helpPage() : page === "credits" ? creditsPage() : startPage();
}

async function route() {
  const mine = ++drawing;
  noticeBox.replaceChildren();
  try {
    const el = await build();
    if (mine !== drawing) return;
    main.replaceChildren(el);
    window.scrollTo(0, 0);
    main.focus({ preventScroll: true });
  } catch (e) {
    if (mine !== drawing) return;
    main.replaceChildren(h("div", { class: "read" }, h("h1", null, "That page didn't open"), h("p", null, e.message),
      h("p", null, h("a", { class: "btn", href: "#/" }, "Back to the start"))));
  }
}

// After an edit: the same page with fresh data, where the person was.
export async function redraw() {
  const mine = ++drawing, y = window.scrollY, key = document.activeElement && document.activeElement.dataset.focus;
  const el = await build();
  if (mine !== drawing) return;
  main.replaceChildren(el);
  window.scrollTo(0, y);
  const back = key && main.querySelector('[data-focus="' + CSS.escape(key) + '"]');
  if (back) back.focus({ preventScroll: true });
}

export function opened(state) { save = state; closeAll(); go("/save/" + state.id + "/quick"); }

// A file dropped anywhere on the page is opened; without this the browser would leave the page to show it.
for (const type of ["dragover", "drop"]) window.addEventListener(type, (e) => e.preventDefault());
window.addEventListener("hashchange", route);
route();
