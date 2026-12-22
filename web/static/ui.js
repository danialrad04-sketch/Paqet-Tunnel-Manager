const $ = (selector) => document.querySelector(selector);
const icons = {
  shield: '<path d="M12 3 4 6v5c0 5 3 8 8 10 5-2 8-5 8-10V6l-8-3Z"/><path d="m9 12 2 2 4-4"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  route: '<circle cx="5" cy="18" r="2"/><circle cx="19" cy="6" r="2"/><path d="M7 18h9a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h9"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.1M7 16.5h.1M12 7.5h5M12 16.5h5"/>',
  activity: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  pause: '<circle cx="12" cy="12" r="9"/><path d="M10 9v6m4-6v6"/>',
  alert: '<path d="m12 3 10 17H2L12 3Zm0 6v4m0 3h.01"/>',
  refresh: '<path d="M20 7v5h-5M4 17v-5h5m10.7-1A8 8 0 0 0 6 6m12 12a8 8 0 0 1-13.7-5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 5 5"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  logout: '<path d="M10 4H5v16h5m4-12 4 4-4 4m-4-4h11"/>',
  tunnel: '<path d="M3 20v-8a9 9 0 0 1 18 0v8"/><path d="M7 20v-7a5 5 0 0 1 10 0v7"/><path d="M3 20h18"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 8.7-8.7M17 6l2.5 2.5M15 8l2 2"/>',
  archive: '<rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9M10 13h4"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h10"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  upload: '<path d="M12 15V4m0 0L8 8m4-4 4 4M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  sliders: '<path d="M4 6h10m4 0h2M4 12h4m4 0h8M4 18h12m4 0h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  code: '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-14-2 18"/>',
  play: '<path d="M7 5v14l11-7L7 5Z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="m12 12 6-6"/>',
  network: '<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-2h12v2"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  trash: '<path d="M4 7h16M10 11v6m4-6v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
  arrow: '<path d="M15 6l-6 6 6 6"/>',
  "arrow-right": '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  github: '<path d="M9 18c-4 .8-4-2-6-2m12 5v-3.9c0-1 .1-1.7-.5-2.4 2.4-.3 4.9-1.2 4.9-5.4a4.2 4.2 0 0 0-1.1-3 4 4 0 0 0-.1-3s-.8-.3-3.1 1.2a11.5 11.5 0 0 0-6.2 0C6.6 3 5.8 3.3 5.8 3.3a4 4 0 0 0-.1 3 4.2 4.2 0 0 0-1.1 3c0 4.2 2.5 5.1 4.9 5.4-.6.7-.5 1.4-.5 2.4V21"/>',
  history: '<path d="M3 11a9 9 0 1 1 2.4 6M3 4v7h7m2-4v5l3 2"/>',
  book: '<path d="M12 7a5 5 0 0 0-4-2H3v14h5a5 5 0 0 1 4 2m0-14a5 5 0 0 1 4-2h5v14h-5a5 5 0 0 0-4 2V7"/>',
  file: '<path d="M5 3h9l5 5v13H5zM14 3v5h5M8 13h8m-8 4h8"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  save: '<path d="M4 4h13l3 3v13H4zM8 4v6h8V4M8 20v-6h8v6"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
};
function icon(name) {
  return '<svg viewBox="0 0 24 24" aria-hidden="true">' + icons[name] + '</svg>';
}
document.querySelectorAll("[data-icon]").forEach((el) => { el.innerHTML = icon(el.dataset.icon); });

function iconElement(name, className = "") {
  const marker = document.createElement("span");
  marker.dataset.icon = name;
  marker.className = className;
  marker.innerHTML = icon(name);
  return marker;
}

for (const dialog of document.querySelectorAll("[data-dialog-icon]")) {
  const title = dialog.querySelector("h2");
  if (title) {
    const badge = iconElement(dialog.dataset.dialogIcon, "dialog-title-icon");
    const content = title.parentElement.parentElement.classList.contains("modal-head") ? title.parentElement : title;
    const heading = document.createElement("div");
    heading.className = "dialog-heading";
    content.replaceWith(heading);
    heading.append(badge, content);
  }
}

function labelButton(button, text, glyph) {
  button.replaceChildren(iconElement(glyph), document.createTextNode(text));
}


/* Theme: per-browser preference, falls back to the system setting. */
function storedTheme() {
  try { return localStorage.getItem("paqet-theme"); } catch { return null; }
}
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#fafafa" : "#09090b";
}
applyTheme(storedTheme() || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
$("#theme").onclick = () => {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  applyTheme(next);
  try { localStorage.setItem("paqet-theme", next); } catch { /* storage unavailable */ }
};

/* Mobile navigation drawer */
const mobileLayout = matchMedia("(max-width: 960px)");
function setMenu(open) {
  const drawer = $("#sidebar");
  const wasOpen = drawer.classList.contains("open");
  drawer.classList.toggle("open", open);
  drawer.inert = mobileLayout.matches && !open;
  $("main").inert = open;
  $("#menu-open").setAttribute("aria-expanded", String(open));
  $("#scrim").hidden = !open;
  $("#skip-content").inert = open;
  if (open) $("#menu-close").focus();
  else if (wasOpen && mobileLayout.matches) $("#menu-open").focus();
}
mobileLayout.addEventListener("change", () => setMenu(false));
setMenu(false);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !document.querySelector("dialog[open]") && $("#sidebar").classList.contains("open")) setMenu(false);
});
$("#menu-open").onclick = () => setMenu(true);
$("#menu-close").onclick = $("#scrim").onclick = () => setMenu(false);

/* Promise-based confirm that matches the panel instead of window.confirm */
function confirmAction(text, {ok = "ادامه", danger = false} = {}) {
  const dialog = $("#confirm-dialog");
  $("#confirm-text").textContent = text;
  labelButton($("#confirm-ok"), ok, danger ? "alert" : "check");
  $("#confirm-ok").className = "btn " + (danger ? "destructive" : "primary");
  return new Promise((resolve) => {
    const finish = (value) => {
      $("#confirm-ok").onclick = $("#confirm-cancel").onclick = null;
      dialog.onclose = null;
      if (dialog.open) dialog.close();
      resolve(value);
    };
    $("#confirm-ok").onclick = () => finish(true);
    $("#confirm-cancel").onclick = () => finish(false);
    dialog.onclose = () => finish(false);
    dialog.showModal();
    (danger ? $("#confirm-cancel") : $("#confirm-ok")).focus();
  });
}
const digits = new Intl.NumberFormat("fa-IR");let toastTimeout;

function showError(selector, message = "") {
  const target = $(selector);
  target.textContent = message;
  target.hidden = !message;
}
function toast(message, error = false) {
  $("#toast").textContent = message;
  $("#toast").classList.toggle("is-error", error);
  $("#toast").hidden = false;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => { $("#toast").hidden = true; }, 3300);
}
let sessionGeneration = 0;
async function api(path, body, keepLogin = true) {
  const generation = sessionGeneration;
  const controller = new AbortController();
  const bounded = ["xray-connector", "quick-tunnel", "session"].includes(path) || path==="overview" || path.startsWith("tunnel-jobs/") || body?.request_id || /\/(logs|tune)$/.test(path);
  const timer = bounded ? setTimeout(() => controller.abort(), 16000) : null;
  let response;
  try {
    response = await fetch("/api/" + path, {
      signal: controller.signal,
      cache: "no-store",
      credentials: "same-origin",
      ...(body === undefined ? {} : {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
      }),
    });
  } catch {
    clearTimeout(timer);
    throw Object.assign(new Error(controller.signal.aborted ? "زمان دریافت پاسخ از میزبان تمام شد." :
      "مرورگر به پنل دسترسی ندارد. نشانی پنل و وضعیت پراکسی یا اتصال SSH را بررسی کنید."), {offline:true});
  }
  let data;
  try {
    data = await response.json().catch(() => null);
  } finally { clearTimeout(timer); }
  if (generation !== sessionGeneration) throw new Error("نشست تغییر کرده است.");
  if (response.status === 401 && keepLogin) showLogin();
  if (!response.ok || data === null) {
    throw Object.assign(new Error(data?.error || (response.ok ? "پاسخ API پنل معتبر نیست." : "پنل پاسخ HTTP " + response.status + " برگرداند.")),
      {offline:data===null || [502,503,504].includes(response.status)});
  }
  return data;
}
function showLogin() {
  sessionGeneration++;
  document.dispatchEvent(new Event("paqet-session-ended"));
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  $("#workspace").hidden = true;
  $("#checks-key").value = "";
  $("#checks-key-box").hidden = true;
  $("#checks-form").elements.peer_key.value = "";
  $("#login").hidden = false;
  $("#login-form").elements.token.focus();
}
function cell(row, value, tag = "span") {
  const element = document.createElement(tag);
  element.textContent = value;
  row.insertCell().append(element);
  return element;
}
function reportList(title, lines, direction = "auto") {
  const item = document.createElement("article");
  const heading = document.createElement("h3");
  heading.textContent = title;
  const list = document.createElement("ul");
  for (const value of lines.length ? lines : ["داده‌ای ثبت نشده است."]) {
    const row = document.createElement("li");
    row.dir = direction;
    row.textContent = value;
    list.append(row);
  }
  item.append(heading, list);
  return item;
}
function listEntry(list, label, detail) {
  const row = document.createElement("li");
  const title = document.createElement("strong");
  title.textContent = label;
  row.append(title);
  if (detail) {
    const address = document.createElement("code");
    address.dir = "ltr";
    address.textContent = detail;
    row.append(address);
  }
  list.append(row);
  return row;
}
function listButton(row, title, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn outline sm";
  button.textContent = title;
  button.onclick = async () => {
    button.disabled = true;
    try { await action(); } finally { button.disabled = false; }
  };
  row.append(button);
}
function downloadJson(filename, value) {
  downloadFile(filename, JSON.stringify(value, null, 2), "application/json");
}

function downloadFile(filename, value, type) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([value], {type}));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function jsonFile(input) {
  const file = input.files[0];
  if (!file) return undefined;
  if (file.size > 65536) throw Error("فایل اتصال بیش از ۶۴ کیلوبایت است.");
  try { return JSON.parse(await file.text()); }
  catch { throw Error("ساختار JSON فایل اتصال معتبر نیست."); }
}

function animateWorkspaceTabs(nav, previous, current) {
  if (!previous || !current || previous === current || !current.offsetWidth ||
      document.documentElement.classList.contains("quiet-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  nav.querySelector(".workspace-tab-trail")?.remove();
  const bounds = nav.getBoundingClientRect();
  const before = previous.getBoundingClientRect();
  const after = current.getBoundingClientRect();
  const trail = document.createElement("span");
  trail.className = "workspace-tab-trail";
  trail.setAttribute("aria-hidden", "true");
  trail.style.width = after.width + "px";
  trail.style.left = after.left - bounds.left + "px";
  trail.style.top = after.bottom - bounds.top - 3 + "px";
  nav.append(trail);
  const x = before.left - after.left, y = before.bottom - after.bottom;
  trail.animate([{transform:`translate(${x}px, ${y}px) scaleX(${before.width / after.width})`, opacity:.55},
                 {transform:"none", opacity:0}], {duration:280,easing:"cubic-bezier(.22,1,.36,1)"})
    .finished.then(() => trail.remove(), () => trail.remove());
}

function selectPanelView(root, name) {
  const nav = root.querySelector(":scope > [data-section-nav]");
  const previous = nav.querySelector('[aria-current="page"]');
  for (const button of nav.querySelectorAll("[data-section-tab]")) {
    if (button.dataset.sectionTab === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  animateWorkspaceTabs(nav, previous, nav.querySelector('[aria-current="page"]'));
  for (const panel of root.querySelectorAll(":scope > [data-section-view]")) {
    panel.hidden = panel.dataset.sectionView !== name;
  }
}

export { animateWorkspaceTabs, selectPanelView, $, api, cell, confirmAction, digits, downloadFile, downloadJson, icon, iconElement, jsonFile, labelButton, listButton, listEntry, reportList, setMenu, showError, showLogin, toast };

const displayDialog = $("#display-dialog");
const preferenceKey = "paqet.display.v1";
const preferences = Array.from(document.querySelectorAll("#display-controls input"));
function updateDisplay(saved, persist) {
  const values = {};
  for (const control of preferences) {
    control.checked = saved[control.id] === true;
    document.documentElement.classList.toggle(control.id, control.checked);
    values[control.id] = control.checked;
  }
  if (!persist) return;
  try {
    localStorage.setItem(preferenceKey, JSON.stringify(values));
    $("#display-save-state").textContent = "تنظیمات در همین مرورگر ذخیره شد.";
  } catch {
    $("#display-save-state").textContent = "ذخیره‌سازی مرورگر در دسترس نیست. تغییرات تا بارگذاری مجدد فعال‌اند.";
  }
}
try { updateDisplay(JSON.parse(localStorage.getItem(preferenceKey)) || {}, false); }
catch { updateDisplay({}, false); }
$("#display-controls").onchange = () => updateDisplay(Object.fromEntries(preferences.map(c => [c.id,c.checked])), true);
$("#display-reset").onclick = () => updateDisplay({}, true);
$("#display-options").onclick = () => displayDialog.showModal();
$("#skip-content").onclick = () => {
  const current = $("#sidebar [aria-current=page]");
  const title = document.getElementById(current.dataset.page).querySelector("h1,h2");
  title.tabIndex = -1;
  title.focus();
  title.scrollIntoView({block:"start"});
};
$("#sidebar").addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey || !event.target.matches("button")) return;
  const items = Array.from(document.querySelectorAll("#sidebar nav button, #sidebar .sidebar-bottom button"))
    .filter(button => !button.disabled && button.getClientRects().length);
  const position = items.indexOf(event.target);
  const index = {ArrowDown:(position+1)%items.length, ArrowUp:position<=0 ? items.length-1 : position-1,
    Home:0, End:items.length-1}[event.key];
  if (!Number.isInteger(index)) return;
  event.preventDefault();
  items[index].focus();
});
document.addEventListener("keydown", event => {
  if ($("#workspace").hidden || document.querySelector("dialog[open]") ||
      event.target.closest("input,textarea,select,[contenteditable]") || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "?" || event.key === "؟") {
    event.preventDefault();
    displayDialog.showModal();
  }
});
