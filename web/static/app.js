"use strict";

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
  if (open) $("#menu-close").focus();
  else if (wasOpen && mobileLayout.matches) $("#menu-open").focus();
}
mobileLayout.addEventListener("change", () => setMenu(false));
setMenu(false);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && $("#sidebar").classList.contains("open")) setMenu(false);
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
const states = {active:"فعال", inactive:"متوقف", failed:"ناموفق", activating:"در حال شروع",
  deactivating:"در حال توقف", reloading:"در حال بارگذاری", unregistered:"بدون سرویس"};
const roles = {server:"سرور", client:"کلاینت"};
const pages = {"game-vpn":"VPN بازی", overview:"نمای کلی", tunnels:"تونل‌ها", relays:"مسیرها و پایش", "gaming-dns":"DNS گیمینگ", host:"میزبان", servers:"سرورها و آرشیو", updates:"به‌روزرسانی پنل"};
const digits = new Intl.NumberFormat("fa-IR");
let tunnels = [];
let selected;
let loading = false;
let toastTimeout;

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
async function api(path, body, keepLogin = true) {
  const response = await fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (response.status === 401 && keepLogin) showLogin();
  if (!response.ok) throw new Error(data.error || "ارتباط با پنل برقرار نشد.");
  return data;
}
function showLogin() {
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  $("#workspace").hidden = true;
  $("#login").hidden = false;
  $("#login-form").elements.token.focus();
}
function showWorkspace(demo) {
  $("#login").hidden = true;
  $("#workspace").hidden = false;
  $("#demo").hidden = !demo;
  $("#sidebar-host-label").textContent = demo ? "داده‌های نمایشی" : "میزبان محلی";
  $("#logout").hidden = demo;
  selectPage(pageFromLocation(), {history:false});
}
function cell(row, value, tag = "span") {
  const element = document.createElement(tag);
  element.textContent = value;
  row.insertCell().append(element);
  return element;
}
const picked = new Set();
let visibleServices = [];
let bulkRunning = false;

function renderSelection() {
  const header = $("#pick-visible");
  const count = visibleServices.filter((name) => picked.has(name)).length;
  header.checked = count > 0 && count === visibleServices.length;
  header.indeterminate = count > 0 && count < visibleServices.length;
  header.disabled = !visibleServices.length || bulkRunning;
  $("#bulk-actions").hidden = !picked.size;
  $("#bulk-count").textContent = digits.format(picked.size) + " تونل انتخاب شده";
}
$("#pick-visible").onchange = (event) => {
  for (const name of visibleServices) {
    if (event.target.checked) picked.add(name);
    else picked.delete(name);
  }
  render();
};
$("#bulk-clear").onclick = () => {
  picked.clear();
  render();
};
$("#bulk-actions").onsubmit = async (event) => {
  event.preventDefault();
  if (bulkRunning || !picked.size) return;
  const form = event.currentTarget;
  const action = form.elements.action.value;
  const names = [...picked];
  if (action !== "start" && !(await confirmAction("عملیات «" + form.elements.action.selectedOptions[0].text + "» روی " + digits.format(names.length) + " تونل اجرا شود؟", {ok:"اجرا", danger:action === "stop"}))) return;
  bulkRunning = true;
  for (const control of form.elements) control.disabled = true;
  render();
  const result = $("#bulk-result");
  result.hidden = false;
  let succeeded = 0;
  const failures = [];
  try {
    for (const [index, name] of names.entries()) {
      result.textContent = "در حال اجرا · " + digits.format(index + 1) + " / " + digits.format(names.length);
      try {
        await api("tunnels/" + name + "/action", {action});
        succeeded++;
        picked.delete(name);
      } catch (error) {
        failures.push(name + " — " + error.message);
        if ($("#workspace").hidden) break;
      }
    }
    result.textContent = [digits.format(succeeded) + " موفق", ...failures].join("\n");
    await refresh();
  } finally {
    bulkRunning = false;
    for (const control of form.elements) control.disabled = false;
    render();
  }
};

function render() {
  const query = $("#query").value.trim().toLowerCase();
  const status = $("#status").value;
  const role = $("#role").value;
  const visible = tunnels.filter((tunnel) =>
    (!query || (tunnel.name + " " + tunnel.endpoint).toLowerCase().includes(query)) &&
    (!status || tunnel.state === status) && (!role || tunnel.role === role));
  const registered = new Set(tunnels.filter((item) => item.state !== "unregistered").map((item) => item.name));
  for (const name of picked) if (!registered.has(name)) picked.delete(name);
  visibleServices = visible.filter((item) => registered.has(item.name)).map((item) => item.name);
  const rows = $("#rows");
  const focused = rows.contains(document.activeElement) ? document.activeElement.getAttribute("aria-label") : null;
  rows.replaceChildren();
  for (const tunnel of visible) {
    const row = rows.insertRow();
    const pick = cell(row, "", "input");
    pick.type = "checkbox";
    pick.checked = picked.has(tunnel.name);
    pick.disabled = bulkRunning || !registered.has(tunnel.name);
    pick.setAttribute("aria-label", "انتخاب " + tunnel.name);
    pick.parentElement.className = "pick";
    row.classList.toggle("is-picked", pick.checked);
    pick.onchange = () => {
      if (pick.checked) picked.add(tunnel.name);
      else picked.delete(tunnel.name);
      row.classList.toggle("is-picked", pick.checked);
      renderSelection();
    };
    row.ondblclick = (event) => {
      if (!event.target.closest("button, input")) openDetails(tunnel.name);
    };
    const identity = cell(row, "", "button");
    identity.type = "button";
    identity.className = "identity " + (tunnel.role || "");
    identity.setAttribute("aria-label", "باز کردن تونل " + tunnel.name);
    identity.onclick = () => openDetails(tunnel.name);
    const mark = iconElement(tunnel.role === "server" ? "server" : "route", "identity-mark");
    const labels = document.createElement("div");
    labels.className = "identity-labels";
    const name = document.createElement("bdi");
    name.dir = "ltr";
    name.textContent = tunnel.name;
    const roleLabel = roles[tunnel.role] || "نامشخص";
    const mobileRole = document.createElement("small");
    mobileRole.textContent = roleLabel;
    mobileRole.className = "identity-role";
    labels.append(name, mobileRole);
    identity.append(mark, labels);
    cell(row, roleLabel);
    const endpoint = tunnel.endpoint && tunnel.endpoint.startsWith(":") ? "0.0.0.0" + tunnel.endpoint : tunnel.endpoint;
    cell(row, endpoint || "—", "code").dir = "ltr";
    const badge = cell(row, states[tunnel.state] || "نامشخص");
    badge.className = "badge " + (Object.hasOwn(states, tunnel.state) ? tunnel.state : "neutral");
    cell(row, tunnel.mode || "—", "code").dir = "ltr";
    const button = cell(row, "مدیریت", "button");
    button.type = "button";
    button.className = "inline-action";
    button.insertAdjacentHTML("beforeend", icon("chevron"));
    button.setAttribute("aria-label", "جزئیات " + tunnel.name);
    button.onclick = () => openDetails(tunnel.name);
  }
  if (focused) rows.querySelector('[aria-label="' + CSS.escape(focused) + '"]')?.focus({preventScroll:true});
  renderSelection();
  const filtered = Boolean(query || status || role);
  $("#empty").hidden = visible.length > 0;
  rows.closest("table").hidden = visible.length === 0;
  $("#empty-title").textContent = tunnels.length ? "تونلی با این فیلترها پیدا نشد" : "هنوز تونلی ساخته نشده";
  $("#empty-text").textContent = tunnels.length ? "عبارت جست‌وجو یا فیلترها را تغییر دهید."
    : "اولین تونل را بسازید تا وضعیت و گزارش آن اینجا نمایش داده شود.";
  $("#empty-create").hidden = filtered && tunnels.length > 0;
  $("#nav-count").textContent = digits.format(tunnels.length);
  $("#nav-count").hidden = !tunnels.length;
  $("#count").textContent = visible.length
    ? digits.format(visible.length) + " از " + digits.format(tunnels.length) + " تونل"
    : (tunnels.length ? "تونلی با این فیلترها پیدا نشد." : "هنوز سرویسی ثبت نشده است.");
}
const regions = {ir:"ایران", foreign:"خارج"};
const topologies = {client:"میزبان کلاینت", server:"میزبان سرور", mixed:"میزبان سرور و کلاینت", unknown:"نقش هنوز شناسایی نشده"};
let currentPage = "overview";
let latestOverview;
let previousSample;
let interfaceRates = {};

function renderIncident() {
  const bad = tunnels.filter((tunnel) => tunnel.state === "failed");
  $("#incident").hidden = currentPage !== "overview" || bad.length === 0;
  $("#incident-title").textContent = digits.format(bad.length) + " سرویس ناموفق";
  $("#incident-list").textContent = bad.slice(0, 4).map((tunnel) => tunnel.name).join("، ") +
    (bad.length > 4 ? " و " + digits.format(bad.length - 4) + " مورد دیگر" : "");
}
const history = {cpu: [], memory: [], rx: [], tx: []};
const HISTORY = 30;
function push(series, value) {
  series.push(Number.isFinite(value) ? value : null);
  if (series.length > HISTORY) series.shift();
}
function sparkPath(series, max) {
  const points = series.map((value, index) => value === null ? null :
    [(index + HISTORY - series.length) * (120 / (HISTORY - 1)), 31 - Math.min(value / max, 1) * 29]);
  let path = "";
  let pen = false;
  for (const point of points) {
    if (!point) { pen = false; continue; }
    path += (pen ? "L" : "M") + point[0].toFixed(1) + " " + point[1].toFixed(1);
    pen = true;
  }
  return path;
}
function drawSpark(id, series, max = 100) {
  const svg = $(id);
  const line = svg.querySelector(".spark-line");
  const fill = svg.querySelector(".spark-fill");
  const d = sparkPath(series, max);
  line.setAttribute("d", d);
  if (fill) {
    const firstX = d.match(/^M([\d.]+)/)?.[1];
    const lastX = d.match(/([\d.]+) [\d.]+$/)?.[1];
    fill.setAttribute("d", d && firstX && lastX ? d + "L" + lastX + " 32L" + firstX + " 32Z" : "");
  }
}
function drawNet() {
  const max = Math.max(1024, ...history.rx.filter(Number.isFinite), ...history.tx.filter(Number.isFinite)) * 1.15;
  const svg = $("#net-spark");
  svg.querySelector(".rx").setAttribute("d", sparkPath(history.rx, max));
  svg.querySelector(".tx").setAttribute("d", sparkPath(history.tx, max));
}
function percent(selector, value) {
  const valid = Number.isFinite(value) && value >= 0 && value <= 100;
  $(selector).textContent = valid ? digits.format(Math.round(value)) + "٪" : "—";
  $(selector + "-meter").value = valid ? value : 0;
  const key = selector.slice(1);
  push(history[key], valid ? value : NaN);
  drawSpark(selector + "-spark", history[key]);
}
function rate(value) {
  if (!Number.isFinite(value) || value < 0) return "—";
  const unit = value >= 1048576 ? ["MiB/s", 1048576] : value >= 1024 ? ["KiB/s", 1024] : ["B/s", 1];
  return (value / unit[1]).toFixed(unit[1] === 1 ? 0 : 1) + " " + unit[0];
}
function renderRates() {
  const speeds = interfaceRates[$("#sample-interface").value] || [];
  $("#rx").textContent = rate(speeds[0]);
  $("#tx").textContent = rate(speeds[1]);
}
function renderSample(sample, demo) {
  $("#telemetry-note").textContent = demo ? "پایش سیستم‌عامل در حالت نمایشی در دسترس نیست."
    : "نمونه‌برداری هر ۱۰ ثانیه · ترافیک کل رابط انتخابی";
  const counters = sample.interfaces || {};
  const memory = sample.memory || {};
  const seconds = previousSample ? sample.time - previousSample.time : 0;
  interfaceRates = Object.create(null);
  if (seconds > 0) {
    for (const [name, values] of Object.entries(counters)) {
      const old = previousSample.interfaces?.[name];
      if (old) interfaceRates[name] = values.map((value, index) => (value - old[index]) / seconds);
    }
  }
  const select = $("#sample-interface");
  const selection = select.value;
  const names = Object.keys(counters).sort();
  select.replaceChildren(...names.map((name) => new Option(name, name)));
  if (names.includes(selection)) select.value = selection;
  select.disabled = !names.length;
  renderRates();
  const speeds = interfaceRates[select.value] || [];
  push(history.rx, speeds[0]);
  push(history.tx, speeds[1]);
  drawNet();
  const cpu = sample.cpu || [];
  const previousCpu = previousSample?.cpu || [];
  const deltas = cpu.map((value, index) => value - previousCpu[index]);
  const total = deltas.reduce((sum, value) => sum + value, 0);
  percent("#cpu", total > 0 ? (1 - (deltas[3] + deltas[4]) / total) * 100 : NaN);
  percent("#memory", memory.MemTotal > 0 ? (1 - memory.MemAvailable / memory.MemTotal) * 100 : NaN);
  const ready = Boolean(sample.time && (cpu.length || names.length || memory.MemTotal));
  $("#sample-state").textContent = ready ? "در حال پایش" : "داده در دسترس نیست";
  $("#sample-state").className = "badge " + (ready ? "active" : "neutral");
  previousSample = sample;
}
$("#sample-interface").addEventListener("change", () => {
  history.rx.length = history.tx.length = 0;
  drawNet();
  renderRates();
});
$("#show-failed").onclick = () => {
  $("#status").value = "failed";
  $("#query").value = $("#role").value = "";
  selectPage("tunnels");
  render();
};
$("#region-form").elements.region.onchange = (event) => { event.target.dataset.dirty = "true"; };
$("#region-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    await api("region", {region:form.elements.region.value});
    delete form.elements.region.dataset.dirty;
    form.elements.region.blur();
    await refresh();
    toast("موقعیت میزبان ذخیره شد.");
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

function renderPath(overview, activeCount) {
  const local = overview.region === "ir" ? "ایران" : overview.region === "foreign" ? "خارج" : overview.host;
  $("#path-local").textContent = local || "—";
  const peers = [...new Set(tunnels.filter((tunnel) => tunnel.role === "client" && tunnel.endpoint)
    .map((tunnel) => tunnel.endpoint.replace(/:\d+$/, "").replace(/^\[|\]$/g, "")))];
  $("#path-remote").dir = peers.length === 1 ? "ltr" : "auto";
  $("#path-remote").textContent = peers.length === 1 ? peers[0]
    : peers.length > 1 ? digits.format(peers.length) + " سرور"
    : overview.topology === "server" ? "کلاینت‌ها" : "—";
  $("#path-count").textContent = digits.format(activeCount) + " فعال از " + digits.format(tunnels.length);
  $(".path-viz").classList.toggle("idle", activeCount === 0);
}
async function refresh() {
  if (loading) return;
  loading = true;
  $("#refresh").disabled = true;
  try {
    const overview = await api("overview");
    latestOverview = overview;
    updateTransportAvailability(overview.quic);
    tunnels = overview.tunnels;
    const topology = topologies[overview.topology] || topologies.unknown;
    $("#topology").textContent = $("#hero-topology").textContent = topology;
    $("#hero-region").textContent = regions[overview.region] || "موقعیت تعیین نشده";
    const region = $("#region-form").elements.region;
    if (document.activeElement !== region && !region.dataset.dirty) region.value = overview.region || "";
    renderSample(overview.sample || {}, overview.demo);
    renderIncident();
    $("#total").textContent = digits.format(tunnels.length);
    for (const state of ["active", "inactive", "failed"]) {
      $("#" + state).textContent = digits.format(tunnels.filter((tunnel) => tunnel.state === state).length);
    }
    $("#sidebar-host").textContent = overview.host;
    $("#hostname").textContent = overview.host;
    $("#core").textContent = overview.core ? "نصب شده" : "در دسترس نیست";
    $("#updated").textContent = $("#sync-time").textContent = new Date().toLocaleTimeString("fa-IR", {hour:"2-digit", minute:"2-digit", second:"2-digit"});
    $("#sync-state").classList.remove("stale");
    const failedCount = tunnels.filter((tunnel) => tunnel.state === "failed").length;
    const activeCount = tunnels.filter((tunnel) => tunnel.state === "active").length;
    $("#failed").closest(".metric").classList.toggle("hot", failedCount > 0);
    renderPath(overview, activeCount);
    showError("#inventory-error");
    render();
    if ($("#details").open) renderDetails();
  } catch (error) {
    showError("#inventory-error", error.message);
    $("#sync-state").classList.add("stale");
    if ($("#host").hidden === false) toast(error.message, true);
  } finally {
    $("#refresh").disabled = false;
    loading = false;
  }
}
function pageFromLocation() {
  const page = location.hash.slice(1);
  return Object.hasOwn(pages, page) ? page : "overview";
}

function selectPage(page, {history = true, focus = false} = {}) {
  if (!Object.hasOwn(pages, page)) return;
  currentPage = page;
  if (history && pageFromLocation() !== page) {
    window.history.pushState(null, "", page === "overview" ? location.pathname + location.search : "#" + page);
  }
  setMenu(false);
  window.scrollTo({top: 0});
  for (const item of document.querySelectorAll("[data-page]")) {
    const current = item.dataset.page === page;
    item.classList.toggle("selected", current);
    if (current) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  $("#crumb").textContent = pages[page];
  for (const name of Object.keys(pages)) document.getElementById(name).hidden = page !== name;
  $("#quick-panel-update").hidden = page === "updates";
  if (page === "gaming-dns") loadGamingDNS();
  if (page === "game-vpn") { loadGameVPN(); loadGameLibrary(); }
  if (page === "relays") loadRelays();
  if (page === "updates") loadUpdates();
  if (page === "host" && !$("#host-network").hidden) loadReport();
  if (page === "servers") {
    if ($("#servers-archive").hidden) loadHosts();
    else loadArchives();
  }
  if (focus) {
    const title = document.getElementById(page).querySelector("h1, h2");
    title.tabIndex = -1;
    title.focus({preventScroll:true});
  }
  renderIncident();
}

window.addEventListener("hashchange", () => {
  if (!$("#workspace").hidden) selectPage(pageFromLocation(), {history:false});
});

function animateWorkspaceTabs(nav, previous, current) {
  if (!previous || !current || previous === current || !current.offsetWidth ||
      matchMedia("(prefers-reduced-motion: reduce)").matches) return;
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

document.addEventListener("click", event => {
  const button = event.target.closest("[data-section-tab]");
  if (!button) return;
  const root = button.closest("[data-sectioned]");
  const name = button.dataset.sectionTab;
  selectPanelView(root, name);
  if (root.id === "host" && name === "network") loadReport();
  if (root.id === "servers") {
    if (name === "archive") loadArchives();
    else loadHosts();
  }
  if (root.id === "relays" && name === "routes") loadRelays();
});

document.addEventListener("invalid", event => {
  if (!event.target.closest("dialog")) return;
  for (let group = event.target.closest("details"); group; group = group.parentElement.closest("details")) {
    group.open = true;
  }
}, true);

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
async function loadReport() {
  const button = $("#load-report");
  if (button.disabled) return;
  button.disabled = true;
  showError("#report-error");
  try {
    const report = await api("host-report");
    const gib = (bytes) => (bytes / 1073741824).toFixed(1) + " GiB";
    const days = Math.floor(report.uptime / 86400);
    const hours = Math.floor(report.uptime / 3600) % 24;
    const body = $("#host-report");
    body.className = "card-body report-grid";
    body.replaceChildren(
      reportList("سیستم", [report.kernel, "زمان روشن بودن " + digits.format(days) + " روز و " + digits.format(hours) + " ساعت",
        "فضای مصرف‌شدهٔ دیسک " + gib(report.disk[1]) + " از " + gib(report.disk[0])]),
      reportList("رابط‌ها و آدرس‌ها", report.interfaces.map((link) =>
        [link.name, link.state, "MTU " + link.mtu, ...link.addresses].join(" · ")), "ltr"),
      reportList("جدول مسیر اصلی", report.routes.map((route) =>
        [route.destination, route.gateway && "via " + route.gateway, route.interface, route.metric === "" ? "" : "metric " + route.metric].filter(Boolean).join(" · ")), "ltr"),
      reportList("پورت‌های شنود", report.listeners.map(([protocol, address]) => protocol.toUpperCase() + " · " + address), "ltr"),
      reportList("DNS", report.dns, "ltr"),
    );
  } catch (error) {
    showError("#report-error", error.message);
  } finally {
    button.disabled = false;
  }
}
$("#load-report").onclick = loadReport;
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
const hostsForm = $("#hosts-form");
let editingHost;
hostsForm.onreset = () => {
  editingHost = undefined;
  $("#cancel-host-edit").hidden = true;
  showError("#host-edit-error");
};
function renderHosts(hosts) {
  const list = $("#hosts-list");
  list.replaceChildren();
  if (!hosts.length) listEntry(list, "هنوز سروری اضافه نشده است.");
  for (const host of hosts) {
    const address = host.address + ":" + host.port;
    const region = regions[host.region];
    const row = listEntry(list, host.label + (region ? " · " + region : ""), address);
    const link = document.createElement("a");
    link.href = "http://" + address;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "باز کردن پنل";
    row.append(link);
    listButton(row, "ویرایش", async () => {
      $("#host-editor").open = true;
      showError("#host-edit-error");
      editingHost = {address:host.address, port:host.port};
      $("#cancel-host-edit").hidden = false;
      for (const field of ["label", "address", "port", "region"]) hostsForm.elements[field].value = host[field];
      hostsForm.elements.label.focus();
    });
    listButton(row, "حذف از دفتر", async () => {
      showError("#hosts-error");
      try {
        const result = await api("hosts", {...host, action:"remove"});
        renderHosts(result.hosts);
      } catch (error) { showError("#hosts-error", error.message); }
    });
  }
}
async function loadHosts() {
  showError("#hosts-error");
  try { renderHosts((await api("hosts")).hosts); }
  catch (error) { showError("#hosts-error", error.message); }
}
hostsForm.onsubmit = async (event) => {
  event.preventDefault();
  const button = hostsForm.querySelector("[type=submit]");
  button.disabled = true;
  showError("#host-edit-error");
  try {
    const result = await api("hosts", {...Object.fromEntries(new FormData(hostsForm)), action:"save", previous:editingHost});
    renderHosts(result.hosts);
    hostsForm.reset();
    $("#host-editor").open = false;
    $("#host-editor summary").focus({preventScroll:true});
    toast("سرور ذخیره شد.");
  } catch (error) { showError("#host-edit-error", error.message); }
  finally { button.disabled = false; }
};
async function loadArchives() {
  const list = $("#archives-list");
  showError("#archives-error");
  try {
    const {names} = await api("archives");
    list.replaceChildren();
    if (!names.length) listEntry(list, "آرشیو خالی است.");
    for (const name of names) {
      const row = listEntry(list, name);
      listButton(row, "بازیابی تونل", async () => {
        if (!(await confirmAction("تونل " + name + " با وضعیت پیشین سرویس بازیابی شود؟", {ok:"بازیابی"}))) return;
        try {
          await api("archives/" + name + "/restore", {});
          await loadArchives();
          await refresh();
          toast("تونل از آرشیو بازیابی شد.");
        } catch (error) { showError("#archives-error", error.message); }
      });
    }
  } catch (error) { showError("#archives-error", error.message); }
}

const create = $("#create-form");
const createSubmit = create.querySelector("[type=submit]");
let createSaving = false;
let creationReview;
let creationRevision = 0;
let peerTransport;
let peerFileLoading = false;

function clearGuidedReview() {
  creationReview = undefined;
  creationRevision++;
  $("#guided-review").hidden = true;
  updateCreateMethod();
}

function updateQuickForward() {
  const custom = Boolean($("#forward-rows").children.length);
  $("#service-port-label").hidden = custom;
  create.elements.service_port.disabled = custom || create.elements.role.value !== "client";
}

for (const method of create.querySelectorAll('[name="method"]')) {
  method.onchange = updateCreateMethod;
}

function updateCreateMethod() {
  const method = create.elements.method.value;
  const paqet = method === "paqet";
  const unavailable = ["quic", "dual"].includes(method) && quicAvailable !== true;
  const fields = $("#paqet-create-fields");
  fields.hidden = fields.disabled = !paqet;
  const confirm = Boolean(creationReview);
  labelButton(createSubmit, paqet ? (confirm ? "تأیید و راه‌اندازی" : "دیدن پیش‌نمایش") : "ادامهٔ تنظیم " + routeNames[method],
    paqet ? (confirm ? "play" : "search") : "arrow");
  createSubmit.disabled = createSaving || (paqet && peerFileLoading) || unavailable;
  const status = $("#create-quic-status");
  status.hidden = !unavailable;
  status.textContent = quicAvailable == null ? "در حال بررسی پشتیبانی QUIC…" :
    "برای استفاده از QUIC روی این سرور، نصب‌کننده را با گزینهٔ --with-quic اجرا کنید.";
}

for (const radio of create.querySelectorAll('[name="role-pick"]')) {
  radio.onchange = () => { create.elements.role.value = radio.value; useRole(); clearGuidedReview(); };
}
function useRole() {
  const client = create.elements.role.value === "client";
  for (const radio of create.querySelectorAll('[name="role-pick"]')) radio.checked = radio.value === create.elements.role.value;
  $("#remote-label").hidden = $("#forwards").hidden = $("#guided-peer-fields").hidden = $("#guided-connection").hidden = !client;
  $("#guided-intro-text").textContent = client
    ? "فایل اتصال و پورت سرویس را بدهید. پنل بقیهٔ مسیر را برای بازبینی آماده می‌کند."
    : "نام، کلید، پورت آزاد و تنظیمات شبکه در صورت نیاز خودکار تعیین می‌شوند.";
  $("#guided-server-overrides").hidden = client;
  create.elements.server_port.disabled = create.elements.server_key.disabled = client;
  create.elements.port.required = client;
  create.elements.port.disabled = create.elements.key.disabled = !client;
  create.elements.port.placeholder = client ? "از فایل اتصال" : "انتخاب پورت آزاد";
  create.elements.remote.disabled = !client;
  create.elements.remote.required = client;
  create.elements.key.required = client;
  create.elements.key.placeholder = client ? "کلید مشترک سرور" : "برای ساخت خودکار خالی بگذارید";
  $("#forwards").querySelectorAll("input, select").forEach((field) => { field.disabled = !client; });
  updateQuickForward();
}
function addForward() {
  if ($("#forward-rows").children.length >= 24) return;
  const row = document.createElement("div");
  row.className = "forward-row";
  row.innerHTML = '<label>IP ورودی کلاینت<input data-field="listen_ip" dir="ltr" value="0.0.0.0" required></label>' +
    '<label>پورت ورودی<input data-field="listen" dir="ltr" type="number" min="1" max="65535" required></label>' +
    '<label>IP مقصد از سمت سرور<input data-field="target_ip" dir="ltr" value="127.0.0.1" required></label>' +
    '<label>پورت مقصد<input data-field="target" dir="ltr" type="number" min="1" max="65535" required></label>' +
    '<label>پروتکل<select data-field="protocol" dir="ltr"><option value="tcp">TCP</option><option value="udp">UDP</option><option value="both">TCP/UDP</option></select></label>' +
    '<button type="button" class="btn ghost icon" aria-label="حذف قانون">' + icon("trash") + '</button>';
  row.querySelector("button").onclick = () => {
    row.remove();
    updateQuickForward();
    updateCreatePreview();
    clearGuidedReview();
  };
  if (!$("#forward-rows").children.length && create.elements.service_port.value) {
    row.querySelector('[data-field="listen"]').value = row.querySelector('[data-field="target"]').value = create.elements.service_port.value;
  }
  $("#forward-rows").append(row);
  updateQuickForward();
  updateCreatePreview();
  clearGuidedReview();
  row.querySelector("input").focus();
}
function displayGuidedReview(report) {
  $("#guided-facts").replaceChildren();
  for (const [label, value, ltr] of [
    ["نام تونل", report.name, true], ["شبکهٔ محلی", report.interface + " · " + report.local, true],
    ["MAC دروازه", report.gateway_mac, true],
    [report.role === "server" ? "شنود Paqet" : "سرور خارج", report.endpoint, true],
    ["KCP", report.kcp.mode + " · MTU " + report.kcp.mtu + " · " + report.kcp.block + " · ×" + report.kcp.conn, true],
    ["سقف پیشنهادی MTU رابط", report.kcp.link_limit ?? "—", true],
    ["اعتبارسنجی", report.native_checked ? "پنل و هستهٔ Paqet" : "پنل", false],
  ]) {
    const item = document.createElement("div");
    const term = document.createElement("dt");
    term.textContent = label;
    const detail = document.createElement("dd");
    detail.textContent = value;
    detail.dir = ltr ? "ltr" : "auto";
    item.append(term, detail);
    $("#guided-facts").append(item);
  }
  const list = $("#guided-forward-list");
  list.replaceChildren();
  for (const text of [...report.forward.map(rule => rule.protocol.toUpperCase() + " · " + rule.listen + " → " + rule.target),
                       ...report.socks.map(address => "SOCKS5 · " + address)]) {
    const item = document.createElement("li");
    item.dir = "ltr";
    item.textContent = text;
    list.append(item);
  }
  list.hidden = !list.children.length;
  $("#guided-review").hidden = false;
  $("#guided-review-title").focus();
}

create.addEventListener("input", clearGuidedReview);
$("#guided-connection").addEventListener("invalid", () => { $("#guided-connection").open = true; }, true);
create.addEventListener("submit", async (event) => {
  event.preventDefault();
  const method = create.elements.method.value;
  if (method !== "paqet") {
    if (["quic", "dual"].includes(method) && quicAvailable !== true) return;
    const role = create.elements.role.value === "client" ? "entry" : "receiver";
    $("#create-dialog").close();
    openRelay(undefined, {role, method});
    return;
  }
  const data = Object.fromEntries(new FormData(create));
  delete data.method;
  delete data["role-pick"];
  data.guided = true;
  data.auto_mtu = create.elements.auto_mtu.checked;
  if (data.role === "server") {
    data.port = data.server_port || "";
    data.key = data.server_key || "";
  }
  delete data.server_port;
  delete data.server_key;
  if (peerTransport && data.role === "client") data.transport = peerTransport;
  if (data.role === "client") {
    data.forwards = Array.from($("#forward-rows").children, (row) =>
      Object.fromEntries(Array.from(row.querySelectorAll("[data-field]"), (field) => [field.dataset.field, field.value])));
  }
  const confirmed = creationReview;
  const requestedRevision = creationRevision;
  createSaving = true;
  updateCreateMethod();
  showError("#create-error");
  try {
    if (!confirmed) {
      const review = await api("tunnels/preview", data);
      if (!$("#create-dialog").open || creationRevision !== requestedRevision) return;
      creationReview = review;
      displayGuidedReview(review);
      return;
    }
    const result = await api("tunnels", {...data, confirmed});
    $("#create-dialog").close();
    if (result.key) {
      $("#key-value").value = result.key;
      $("#key-dialog").showModal();
    }
    toast("تونل ایجاد شد.");
    await refresh();
  } catch (error) {
    if (confirmed) clearGuidedReview();
    showError("#create-error", error.message);
  } finally {
    createSaving = false;
    updateCreateMethod();
  }
});
const batch = $("#batch-form");
const batchDialog = $("#batch-dialog");
const batchResult = $("#batch-result");
let batchRunning = false;
batchDialog.addEventListener("cancel", (event) => {
  if (batchRunning) event.preventDefault();
});
batchDialog.addEventListener("close", () => {
  batch.reset();
  batchResult.textContent = "";
  batchResult.hidden = true;
  showError("#batch-error");
});
$("#open-batch").onclick = () => batchDialog.showModal();
const batchHint = $("#batch-file-name").textContent;
$("#batch-file").onchange = () => {
  const file = $("#batch-file").files[0];
  $("#batch-file-name").textContent = file ? file.name + " · " + digits.format(Math.ceil(file.size / 1024)) + " کیلوبایت" : batchHint;
};
batch.addEventListener("reset", () => { $("#batch-file-name").textContent = batchHint; });
batch.onsubmit = async (event) => {
  event.preventDefault();
  const file = $("#batch-file").files[0];
  showError("#batch-error");
  batchResult.hidden = true;
  batchResult.textContent = "";
  let entries;
  try {
    if (!file || file.size > 65536) throw new Error("حجم فایل باید کمتر از ۶۴ کیلوبایت باشد.");
    entries = JSON.parse(await file.text());
    if (!Array.isArray(entries) || entries.length < 1 || entries.length > 20 ||
        entries.some((entry) => !entry || typeof entry.name !== "string" || !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}$/.test(entry.name))) {
      throw new Error("فایل باید یک آرایه شامل ۱ تا ۲۰ تونل با نام معتبر باشد.");
    }
    if (new Set(entries.map((entry) => entry.name)).size !== entries.length) {
      throw new Error("نام تونل‌ها در فایل باید یکتا باشد.");
    }
  } catch (error) {
    showError("#batch-error", error instanceof SyntaxError ? "فایل JSON معتبر نیست." : error.message);
    return;
  }
  batchRunning = true;
  const buttons = batch.querySelectorAll("button");
  buttons.forEach((button) => { button.disabled = true; });
  batchResult.hidden = false;
  const output = [];
  try {
    for (const [index, entry] of entries.entries()) {
      batchResult.textContent = [...output, "در حال ساخت " + digits.format(index + 1) + " / " + digits.format(entries.length)].join("\n");
      try {
        const result = await api("tunnels", entry, false);
        output.push(entry.name + " — ایجاد شد" + (result.key ? "\n" + result.key : ""));
      } catch (error) {
        output.push(entry.name + " — " + error.message);
      }
    }
    batchResult.textContent = output.join("\n");
    await refresh();
  } finally {
    batchRunning = false;
    buttons.forEach((button) => { button.disabled = false; });
  }
};

function renderDetails() {
  const tunnel = tunnels.find((entry) => entry.name === selected);
  if (!tunnel) return;
  $("#detail-name").textContent = selected;
  $("#detail-state").textContent = [roles[tunnel.role], states[tunnel.state] || "نامشخص",
    tunnel.enabled ? "اجرای خودکار روشن" : "اجرای خودکار خاموش"].filter(Boolean).join(" · ");
  const registered = tunnel.state !== "unregistered";
  $(".service-actions").hidden = $("#log-head").hidden = $("#logs").hidden = !registered;
  $("#edit-config").hidden = !tunnel.editable;
  $("#edit-forward").hidden = $("#edit-config").hidden || tunnel.role !== "client";
  $("#config-history").hidden = !tunnel.editable;
  $("#export-recovery").hidden = !tunnel.editable || tunnel.role !== "client";
  $("#config-rotation").hidden = !tunnel.editable || !registered ||
    !(tunnel.role === "server" || tunnel.forwards.some(rule => rule.protocol === "tcp"));
  $("#export-peer").hidden = $("#edit-config").hidden || tunnel.role !== "server";
  $("#restore").hidden = !tunnel.backup;
  $("#refresh-network").hidden = !tunnel.tunable;
  $("#archive-control").hidden = !tunnel.archivable;
  const listeners = tunnel.forwards.filter(rule => rule.protocol === "tcp").map(rule => rule.listen);
  const choices = $("#probe-listen");
  if (JSON.stringify(listeners) !== choices.dataset.listeners) {
    choices.replaceChildren(...listeners.map(value => new Option(value, value)));
    choices.dataset.listeners = JSON.stringify(listeners);
    clearProbe();
  }
  $("#probe-section").hidden = tunnel.role !== "client" || tunnel.state !== "active" || !listeners.length;
  if ($("#probe-section").hidden) clearProbe();
  $("#stability-section").hidden = !tunnel.editable || !["client", "server"].includes(tunnel.role);
  $("#core-probe-section").hidden = tunnel.role !== "client" || !tunnel.editable || !latestOverview?.core_probe;
  $("#diagnostic").hidden = !registered || tunnel.role !== "client" || !tunnel.endpoint;
  const facts = $("#detail-facts");
  facts.replaceChildren();
  for (const [label, value] of [
    ["آدرس", tunnel.endpoint], ["رابط شبکه", tunnel.interface], ["IPv4 محلی", tunnel.local],
    ["منبع نقش", {explicit:"نقش ثبت‌شده در YAML",inferred:"استنباط از آدرس پیکربندی",unknown:"نامشخص"}[tunnel.evidence]],
    ["منبع تنظیمات", {default:"فایل استاندارد",alternate:"مسیر جایگزین در systemd",unresolved:"مسیر قابل تأیید نیست",file:"فایل بدون سرویس"}[tunnel.source]],
    ["شناسهٔ پردازش", tunnel.pid !== "0" && tunnel.pid],
    ["تعداد راه‌اندازی مجدد", tunnel.restarts], ["نتیجهٔ systemd", tunnel.result], ["آخرین فعال‌سازی", tunnel.since],
  ]) {
    if (!value || value === "n/a") continue;
    const item = document.createElement("div");
    const title = document.createElement("dt");
    const text = document.createElement("dd");
    title.textContent = label;
    text.textContent = value;
    text.dir = "auto";
    item.append(title, text);
    facts.append(item);
  }
  $("#detail-forwards").hidden = !tunnel.forwards.length;
  $("#forward-list").replaceChildren(...tunnel.forwards.map((rule) => {
    const line = document.createElement("li");
    line.textContent = rule.protocol.toUpperCase() + " · " + rule.listen + " → " + rule.target;
    return line;
  }));
  $("#autostart").dataset.action = tunnel.enabled ? "disable" : "enable";
  $("#autostart").textContent = tunnel.enabled ? "خاموش کردن اجرای خودکار" : "روشن کردن اجرای خودکار";
}
async function loadLogs() {
  const name = selected;
  $("#reload-logs").disabled = true;
  try {
    const {logs} = await api("tunnels/" + name + "/logs");
    if (selected === name) $("#logs").textContent = logs || "گزارشی ثبت نشده است.";
  } catch (error) {
    if (selected === name) showError("#detail-error", error.message);
  } finally {
    $("#reload-logs").disabled = false;
  }
}
const tuning = $("#tuning");
const tune = $("#tune-form");
const kcpFields = ["nodelay","interval","resend","nocongestion","rcvwnd","sndwnd","smuxbuf","streambuf",
  "dshard","pshard","smuxkalive","smuxktimeout","wdelay","acknodelay"];
for (const key of kcpFields) {
  const label = document.createElement("label");
  label.textContent = key;
  label.className = "field";
  const boolean = ["wdelay", "acknodelay"].includes(key);
  const field = document.createElement(boolean ? "select" : "input");
  field.name = key;
  field.dir = "ltr";
  if (boolean) field.append(new Option("پیش‌فرض", ""), new Option("true"), new Option("false"));
  else { field.type = "number"; field.min = "0"; field.max = "2147483647"; field.placeholder = "پیش‌فرض"; }
  label.append(field);
  $("#advanced-kcp").append(label);
}
tune.onsubmit = async (event) => {
  event.preventDefault();
  const submit = tune.querySelector("[type=submit]");
  submit.disabled = true;
  showError("#detail-error");
  try {
    await api("tunnels/" + selected + "/tune", Object.fromEntries(new FormData(tune)));
    tuning.open = false;
    toast("تنظیمات ذخیره شد.");
    await refresh();
    if ($("#details").open) await loadLogs();
  } catch (error) {
    showError("#detail-error", error.message);
  } finally {
    submit.disabled = false;
  }
};
tuning.addEventListener("toggle", () => {
  if (!tuning.open) return;
  const tunnel = tunnels.find((entry) => entry.name === selected);
  if (!tunnel) return;
  tune.reset();
  tune.elements.mtu.value = tunnel.mtu || "1350";
  for (const field of ["tcpbuf","udpbuf","sockbuf"]) tune.elements[field].value = tunnel.buffers?.[field] ?? "";
  tune.elements.level.value = tunnel.level || "";
  tune.elements.conn.value = tunnel.conn || "1";
  for (const key of kcpFields) tune.elements[key].value = tunnel.advanced?.[key] ?? "";
});
let stabilityReport;

function clearStability() {
  stabilityReport = undefined;
  $("#stability-apply").hidden = true;
  $("#stability-result").textContent = "";
}

$("#stability-preview").onclick = async () => {
  const name = selected, button = $("#stability-preview"), output = $("#stability-result");
  clearStability();
  button.disabled = true;
  output.textContent = "در حال بررسی MTU و تنظیمات تونل…";
  try {
    const report = await api("tunnels/" + name + "/stability");
    if (name !== selected) return;
    stabilityReport = report;
    output.textContent = "فعلی " + report.before.mode + " · MTU " + report.before.mtu +
      " | پیشنهادی " + report.profile.mode + " · MTU " + report.profile.mtu;
    if (!report.changed) output.textContent += " · همین تنظیمات فعال‌اند.";
    $("#stability-apply").hidden = !report.changed;
  } catch (error) {
    if (name === selected) output.textContent = error.message;
  } finally { button.disabled = false; }
};

$("#stability-apply").onclick = async () => {
  const name = selected, report = stabilityReport, button = $("#stability-apply");
  const agreed = await confirmAction("پروفایل روی همین سمت ذخیره شود؟ سرویس فعال یک بار راه‌اندازی مجدد می‌شود.", {ok:"اعمال"});
  if (!agreed || !report || selected !== name) return;
  button.disabled = true;
  try {
    await api("tunnels/" + name + "/stability", {revision:report.revision, profile:report.profile});
    if (name === selected) {
      clearStability();
      $("#stability-result").textContent = "پروفایل ذخیره شد. آزمون KCP را دوباره اجرا کن.";
    }
    await refresh();
  } catch (error) {
    if (name === selected) $("#stability-result").textContent = error.message;
  } finally { button.disabled = false; }
};

function openDetails(name) {
  selected = name;
  clearStability();
  $("#route-result").textContent = "";
  $("#core-probe-result").textContent = "";
  selectPanelView($("#details [data-sectioned]"), "summary");
  $("#details").scrollTop = 0;
  $("#archive-control").open = false;
  $("#archive-form").reset();
  tuning.open = false;
  tuning.hidden = !tunnels.find((tunnel) => tunnel.name === name)?.tunable;
  renderDetails();
  showError("#detail-error");
  $("#logs").textContent = "در حال دریافت گزارش…";
  $("#details").showModal();
  if (!$("#logs").hidden) loadLogs();
}
document.querySelectorAll(".service-actions button").forEach((button) => {
  button.onclick = async () => {
    const peers = document.querySelectorAll(".service-actions button");
    peers.forEach((peer) => { peer.disabled = true; });
    showError("#detail-error");
    try {
      await api("tunnels/" + selected + "/action", {action:button.dataset.action});
      toast("عملیات سرویس انجام شد.");
      await refresh();
      if ($("#details").open) await loadLogs();
    } catch (error) {
      showError("#detail-error", error.message);
    } finally {
      peers.forEach((peer) => { peer.disabled = false; });
    }
  };
});
$("#reload-logs").onclick = loadLogs;
$("#archive-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("[type=submit]");
  const name = selected;
  button.disabled = true;
  showError("#detail-error");
  try {
    await api("tunnels/" + name + "/archive", {confirmation:form.elements.confirmation.value});
    if (selected === name) $("#details").close();
    await refresh();
    toast("تونل به آرشیو منتقل شد.");
  } catch (error) { if (selected === name) showError("#detail-error", error.message); }
  finally { button.disabled = false; }
};
$("#refresh-network").onclick = async () => {
  const name = selected;
  if (!(await confirmAction("رابط، IPv4 و MAC مسیر جدید اعمال شوند؟ تونل فعال دوباره راه‌اندازی می‌شود.", {ok:"اعمال"}))) return;
  const button = $("#refresh-network");
  button.disabled = true;
  showError("#detail-error");
  try {
    await api("tunnels/" + name + "/network", {});
    await refresh();
    toast("تنظیمات شبکه به‌روزرسانی شد.");
  } catch (error) { if (selected === name) showError("#detail-error", error.message); }
  finally { button.disabled = false; }
};
$("#core-probe").onclick = async () => {
  const name = selected;
  const button = $("#core-probe");
  const output = $("#core-probe-result");
  button.disabled = true;
  output.textContent = "در حال گرفتن پاسخ از همتای Paqet…";
  try {
    const result = await api("tunnels/" + name + "/core-probe", {});
    if (selected !== name) return;
    if (result.demo) {
      output.textContent = "آزمون هسته در حالت نمایشی اجرا نمی‌شود.";
      return;
    }
    const replies = result.samples.filter(sample => sample.ok);
    const elapsed = replies.map(sample => sample.elapsed_ms).join("، ");
    output.textContent = digits.format(replies.length) + " پاسخ از " + digits.format(result.samples.length) +
      (elapsed ? " · زمان رفت‌وبرگشت " + elapsed + " ms" : " · پاسخی از همتا دریافت نشد.") +
      (result.median == null ? "" : " · میانه " + result.median + " ms · بیشینه " + result.max + " ms") +
      (result.jitter == null ? "" : " · نوسان نمونه‌ها " + result.jitter + " ms");
  } catch (error) {
    if (selected === name) output.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};
$("#check-route").onclick = async () => {
  const name = selected;
  const button = $("#check-route");
  button.disabled = true;
  try {
    const report = await api("tunnels/" + name + "/preflight");
    const route = report.route;
    if (selected !== name) return;
    const match = route.matches === true ? "مسیر با تنظیمات تونل هم‌خوان است."
      : route.matches === false ? "رابط یا IP مسیر با تنظیمات تونل فرق دارد." : "پیکربندی رابط برای مقایسه در دسترس نیست.";
    $("#route-result").textContent = match + "\n" + route.local + " → " + route.next_hop + " → " + route.target + " · " + route.interface
      + "\n" + "MTU هسته " + (report.configured_mtu || "—") + " · MTU رابط " + (report.interface_mtu || "—")
      + "\n" + ({ok:"بستهٔ ICMP این اندازه عبور کرد.", too_large:"بستهٔ ICMP برای این مسیر بزرگ است.",
        local_limit:"اندازهٔ بستهٔ Paqet از MTU رابط محلی بیشتر است.", inconclusive:"پاسخ قطعی به ICMP نرسید.",
        unavailable:"آزمون ICMP اجرا نشد.", demo:"دادهٔ نمایشی"})[report.df_test]
      + (report.suggested_mtu ? "\nحداکثر MTU پیشنهادی برای آزمون بعدی " + report.suggested_mtu : "");
  } catch (error) {
    if (selected === name) $("#route-result").textContent = error.message;
  } finally {
    button.disabled = false;
  }
};
$("#restore").onclick = async () => {
  if (!(await confirmAction("تنظیمات پیش از آخرین ویرایش بازیابی شود؟ سرویس فعال دوباره راه‌اندازی می‌شود.", {ok:"بازگردانی"}))) return;
  const button = $("#restore");
  button.disabled = true;
  showError("#detail-error");
  try {
    await api("tunnels/" + selected + "/restore", {});
    await refresh();
    toast("تنظیمات قبلی بازیابی شد.");
  } catch (error) {
    showError("#detail-error", error.message);
  } finally {
    button.disabled = false;
  }
};
$("#add-forward").onclick = addForward;
create.elements.role.onchange = useRole;
$("#key-dialog").addEventListener("close", () => { $("#key-value").value = ""; });
$("#copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("#key-value").value);
    labelButton($("#copy"), "کپی شد", "check");
    toast("کلید در کلیپ‌بورد کپی شد.");
  } catch {
    $("#key-value").select();
  }
};
document.querySelectorAll("[data-close]").forEach((button) => {
  button.onclick = () => button.closest("dialog").close();
});
document.querySelectorAll("[data-create]").forEach((button) => {
  button.onclick = () => {
    create.reset();
    peerTransport = undefined;
    peerFileLoading = false;
    $("#guided-connection").open = false;
    $("#peer-status").textContent = "فایل را از جزئیات تونل روی سرور خارج دریافت کنید.";
    $("#forward-rows").replaceChildren();
    labelButton($("#copy"), "کپی کلید", "copy");
    showError("#create-error");
    if (latestOverview?.region === "ir") create.elements.role.value = "client";
    else if (latestOverview?.region === "foreign") create.elements.role.value = "server";
    else if (["client", "server"].includes(latestOverview?.topology)) create.elements.role.value = latestOverview.topology;
    useRole();
    clearGuidedReview();
    $("#create-advanced").open = false;
    $("#create-dialog").showModal();
  };
});
document.querySelectorAll("[data-page]").forEach((button) => {
  button.onclick = () => selectPage(button.dataset.page, {focus:true});
});
document.querySelectorAll("[data-page-link]").forEach((button) => {
  button.onclick = () => selectPage(button.dataset.pageLink, {focus:true});
});
document.addEventListener("keydown", (event) => {
  if ($("#sidebar").classList.contains("open")) return;
  if (event.key !== "/" || event.ctrlKey || event.metaKey || document.querySelector("dialog[open]")) return;
  if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName) || $("#workspace").hidden) return;
  event.preventDefault();
  if ($("#tunnels").hidden) selectPage("tunnels");
  $("#query").focus();
});
$("#query").oninput = $("#status").onchange = $("#role").onchange = render;
$("#refresh").onclick = refresh;
$("#logout").onclick = async () => {
  try {
    await api("logout", {});
    showLogin();
  } catch (error) {
    toast(error.message, true);
  }
};
$("#login-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  button.disabled = true;
  showError("#login-error");
  try {
    await api("login", {token:form.elements.token.value}, false);
    form.reset();
    showWorkspace(false);
    await refresh();
  } catch (error) {
    showError("#login-error", error.message);
  } finally {
    button.disabled = false;
  }
};
async function init() {
  try {
    const session = await api("session");
    if (session.authenticated) {
      showWorkspace(session.demo);
      await refresh();
    } else showLogin();
  } catch (error) {
    showLogin();
    showError("#login-error", error.message);
  }
}
init();

setInterval(() => {
  if (!document.hidden && !$("#workspace").hidden) refresh();
}, 10000);

$("#peer-file").onchange = async (event) => {
  const field = event.target;
  const file = field.files[0];
  if (peerTransport) {
    for (const name of ["remote", "port", "key"]) create.elements[name].value = "";
    create.elements.mode.value = "fast";
    for (const name of ["mtu", "conn"]) create.elements[name].value = create.elements[name].defaultValue;
    peerTransport = undefined;
  }
  peerFileLoading = Boolean(file);
  clearGuidedReview();
  $("#peer-status").textContent = file ? "در حال خواندن فایل…" : "فایل را از جزئیات تونل روی سرور خارج دریافت کنید.";
  showError("#create-error");
  if (!file) return;
  try {
    if (file.size > 65536) throw Error("فایل اتصال بزرگ است.");
    const profile = JSON.parse(await file.text());
    if (field.files[0] !== file) return;
    const kcp = profile.transport?.kcp;
    if (profile.format !== "paqet-peer-v1" || profile.transport?.protocol !== "kcp" || typeof kcp?.key !== "string") {
      throw Error("فایل اتصال معتبر نیست.");
    }
    if (typeof profile.address === "string") create.elements.remote.value = profile.address;
    create.elements.port.value = profile.port;
    create.elements.key.value = kcp.key;
    create.elements.mode.value = kcp.mode || "fast";
    create.elements.mtu.value = kcp.mtu || 1350;
    create.elements.conn.value = profile.transport.conn || 1;
    peerTransport = profile.transport;
    $("#guided-connection").open = false;
    $("#peer-status").textContent = profile.address
      ? "IP، پورت و تنظیمات سرور از فایل وارد شد."
      : "پورت و تنظیمات وارد شد. IPv4 قابل‌دسترسی سرور خارج را وارد کنید.";
    updateCreatePreview();
  } catch (error) {
    if (field.files[0] !== file) return;
    $("#peer-status").textContent = "فایل دیگری انتخاب کنید یا مشخصات اتصال را دستی وارد کنید.";
    showError("#create-error", error.message);
  } finally {
    if (field.files[0] === file) {
      peerFileLoading = false;
      updateCreateMethod();
    }
  }
};
$("#export-peer").onclick = async () => {
  try {
    const profile = await api("tunnels/" + selected + "/pair");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(profile, null, 2)], {type:"application/json"}));
    link.download = selected + "-peer.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    toast("فایل اتصال حاوی کلید مشترک است.");
  } catch (error) { showError("#detail-error", error.message); }
};
const yamlForm = $("#yaml-form");
let yamlRevision;
function openYaml(name, text, revision) {
  yamlRevision = revision;
  yamlForm.elements.name.value = name;
  yamlForm.elements.name.readOnly = Boolean(revision);
  $("#preview-yaml").hidden = $("#yaml-group-label").hidden = !revision;
  yamlForm.elements.group.value = "";
  $("#yaml-diff").hidden = true;
  yamlForm.elements.yaml.value = text;
  showError("#yaml-error");
  $("#yaml-dialog").showModal();
}
$("#yaml-dialog").addEventListener("close", () => { yamlForm.reset(); yamlRevision = undefined; });
$("#open-yaml-create").onclick = () => openYaml("", "", null);
$("#edit-config").onclick = async () => {
  const name = selected;
  try {
    const result = await api("tunnels/" + name + "/config");
    if ($("#details").open && name === selected) openYaml(name, result.yaml, result.revision);
  } catch (error) { showError("#detail-error", error.message); }
};
yamlForm.onsubmit = async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(yamlForm));
  const button = yamlForm.querySelector("[type=submit]");
  button.disabled = true;
  try {
    const path = "tunnels/" + data.name;
    if (yamlRevision && data.group) {
      await api(path + "/history", {...data, action:"apply_group", revision:yamlRevision});
    } else {
      await api(yamlRevision ? path + "/config" : "tunnels", {...data, revision:yamlRevision});
    }
    $("#yaml-dialog").close();
    await refresh();
    toast("پیکربندی ذخیره شد.");
  } catch (error) { showError("#yaml-error", error.message); }
  finally { button.disabled = false; }
};

let forwardEdit;
function editRule(rule = {listen:"0.0.0.0:", target:"127.0.0.1:", protocol:"tcp"}) {
  const row = document.createElement("div");
  row.className = "forward-row";
  row.innerHTML = '<label>ورودی کلاینت (IP:port)<input required dir="ltr" name="listen"></label><label>مقصد از سرور (host:port)<input required dir="ltr" name="target"></label><label>پروتکل<select name="protocol"><option>tcp</option><option>udp</option></select></label><button type="button" class="btn outline sm">حذف قانون</button>';
  for (const key of ["listen", "target", "protocol"]) row.querySelector("[name="+key+"]").value = rule[key];
  row.querySelector("button").onclick = () => { row.remove(); updateEditPreview(); };
  $("#edit-forward-rows").append(row);
  updateEditPreview();
}
$("#new-forward-rule").onclick = () => editRule();
$("#edit-forward").onclick = async () => {
  const name = selected;
  try {
    const config = await api("tunnels/" + name + "/config");
    if (selected !== name || !$("#details").open) return;
    forwardEdit = {name, revision:config.revision};
    $("#edit-forward-rows").replaceChildren();
    updateEditPreview();
    for (const rule of config.forwards) editRule(rule);
    showError("#forward-error");
    $("#forward-dialog").showModal();
  } catch (error) { showError("#detail-error", error.message); }
};
$("#forward-form").onsubmit = async (event) => {
  event.preventDefault();
  const rules = Array.from($("#edit-forward-rows").children, row =>
    Object.fromEntries(Array.from(row.querySelectorAll("[name]"), field => [field.name, field.value])));
  const button = event.currentTarget.querySelector("[type=submit]");
  button.disabled = true;
  try {
    await api("tunnels/"+forwardEdit.name+"/forwards", {rules, revision:forwardEdit.revision});
    $("#forward-dialog").close();
    await refresh();
    toast("قوانین انتقال ذخیره شد.");
  } catch (error) { showError("#forward-error", error.message); }
  finally { button.disabled = false; }
};

$("#setup-help").onclick = () => $("#guide-dialog").showModal();
let probeGeneration = 0;
function clearProbe() {
  probeGeneration++;
  $("#probe-live").checked = false;
  $("#probe-result").textContent = "";
}
async function probe() {
  const button = $("#probe-now");
  if (button.disabled || !$("#details").open || $("#probe-section").hidden) return;
  const generation = probeGeneration;
  button.disabled = true;
  try {
    const result = await api("tunnels/" + selected + "/probe", {listen:$("#probe-listen").value});
    if (generation !== probeGeneration) return;
    const labels = {demo:"نمونهٔ نمایشی؛ آزمون شبکه اجرا نشد.", tcp:"ورودی TCP اتصال را پذیرفت. پاسخ TLS دریافت نشد.",
      unreachable:"اتصال به ورودی TCP برقرار نشد.", tls:"پاسخ TLS از مسیر فوروارد دریافت شد."};
    const timing = result.status === "tls" ? " · " + result.version + " · " + digits.format(result.ms) + " ms" : "";
    $("#probe-result").textContent = new Date().toLocaleTimeString("fa-IR") + " · " + labels[result.status] + timing;
  } catch (error) {
    if (generation === probeGeneration) $("#probe-result").textContent = error.message;
  } finally { button.disabled = false; }
}
$("#details").addEventListener("close", () => {
  clearProbe();
  if (document.activeElement === document.body && !$("#tunnels").hidden) {
    const label = CSS.escape("باز کردن تونل " + selected);
    $("#rows").querySelector('[aria-label="' + label + '"]')?.focus({preventScroll:true});
  }
});
$("#probe-now").onclick = probe;
$("#probe-listen").onchange = clearProbe;
$("#probe-live").onchange = () => { if ($("#probe-live").checked) probe(); };
setInterval(() => { if (!document.hidden && $("#probe-live").checked) probe(); }, 30000);

const relayForm = $("#relay-form");
const policyNames = {manual:"دستی", failover:"جابه‌جایی پس از خرابی", adaptive:"انتخاب هوشمند"};
const policyHints = {
  manual:"مسیر اتصال‌های جدید را از کارت مسیر انتخاب کنید.",
  failover:"با دو خرابی پیاپی، اتصال‌های جدید به مسیر سالم منتقل می‌شوند.",
  adaptive:"پایش پیوسته مسیر بهتر را انتخاب می‌کند. اگر برقراری مسیر جاری ناموفق باشد، همین اتصال از مسیر جایگزین امتحان می‌شود.",
};
const routeNames = {paqet:"Paqet", https:"HTTPS", quic:"QUIC", dual:"QUIC + HTTPS", standby:"Paqet آماده‌به‌کار"};
let relayProfile, quicProfile, storedRelayPeer, storedQuicPeer, relayLoading = false;
let dualProfile, dualProfileLoading = false;
let quicAvailable;

function downloadJson(filename, value) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type:"application/json"}));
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

function socketLabel(value) {
  if (!value) return "";
  return Array.isArray(value) ? (value[0].includes(":") ? "[" + value[0] + "]" : value[0]) + ":" + value[1] : value;
}

function updateRelayForm() {
  const {role, transport, listen, target, domain, selected: route, primary, backup, probe, probe_host, probe_path} = relayForm.elements;
  const receiver = role.value === "receiver";
  $("#receiver-fields").hidden = !receiver;
  $("#entry-fields").hidden = receiver;
  $("#dual-receiver-hint").hidden = !receiver || transport.value !== "dual";
  domain.required = target.required = receiver;
  $("#relay-title").textContent = receiver ? "گیرنده و گواهی TLS" : "تنظیم مسیر TCP";
  const http = !receiver && ["http", "https"].includes(probe.value);
  probe_host.disabled = probe_path.disabled = !http;
  probe_host.required = http;
  const policy = relayForm.elements.policy;
  const httpsPeer = relayProfile || dualProfile?.https;
  const quicPeer = quicProfile || (quicAvailable ? dualProfile?.quic : undefined);
  const bothAuthenticated = (httpsPeer || storedRelayPeer) && (quicPeer || storedQuicPeer) && !primary.value && !backup.value;
  policy.disabled = receiver || (probe.value === "tcp" && !bothAuthenticated);
  $("#route-policy-hint").textContent = policy.disabled ?
    "برای جابه‌جایی خودکار همراه Paqet، آزمون TLS یا HTTP(S) را انتخاب کنید." : policyHints[policy.value];
  const peer = httpsPeer ? httpsPeer.domain + ":" + httpsPeer.port : storedRelayPeer ? "گیرندهٔ HTTPS ثبت‌شده" : "فایل گیرنده";
  const quic = quicPeer ? quicPeer.domain + ":" + quicPeer.port : storedQuicPeer ? "گیرندهٔ QUIC ثبت‌شده" : "فایل گیرندهٔ QUIC";
  for (const [field, kind, profile, stored] of [["#relay-profile", "https", httpsPeer, storedRelayPeer],
                                                ["#quic-profile", "quic", quicPeer, storedQuicPeer]]) {
    const required = !receiver && route.value === kind && !stored && !profile;
    $(field).required = required;
    $(field + "-status").textContent = profile?.domain || (stored ? "فایل قبلی حفظ می‌شود." :
      required ? "فایل اتصال صادرشده از گیرنده لازم است." : "اختیاری");
  }
  const hops = {paqet:primary.value, standby:backup.value, https:peer, quic};
  listen.placeholder = receiver ? (transport.value === "quic" ? "0.0.0.0:24443" : "0.0.0.0:8443") : "127.0.0.1:24105";
  const destination = /^[0-9]{1,5}$/.test(target.value) ? "127.0.0.1:" + target.value : target.value;
  const activePath = bothAuthenticated && policy.value !== "manual" ? "QUIC / HTTPS" : (hops[route.value] || routeNames[route.value]);
  $("#relay-preview").textContent = receiver
    ? [domain.value || "دامنهٔ خارج", listen.value || listen.placeholder, destination || "مقصد محلی"].join(" → ")
    : ["اتصال کاربر", listen.value || listen.placeholder, activePath, "سرویس روی خارج"].join(" → ");
}

function updateQuicOptions() {
  relayForm.elements.transport.querySelector('[value="quic"]').disabled = !quicAvailable;
  relayForm.elements.transport.querySelector('[value="dual"]').disabled = !quicAvailable;
  relayForm.elements.selected.querySelector('[value="quic"]').disabled = !quicAvailable;
  $("#quic-profile").disabled = !quicAvailable;
}

function updateTransportAvailability(available) {
  if (quicAvailable === available) return;
  quicAvailable = available;
  updateQuicOptions();
  updateCreateMethod();
}

function openRelay(row, {role = "entry", method} = {}) {
  relayForm.reset();
  relayForm.elements.role.value = role;
  if (method) relayForm.elements.transport.value = method;
  $("#relay-method-back").hidden = !method;
  relayProfile = quicProfile = dualProfile = undefined;
  dualProfileLoading = false;
  $("#dual-profile-status").textContent = "از گیرندهٔ ترکیبی خارج دریافت کنید.";
  storedQuicPeer = Boolean(row?.has_quic_peer);
  storedRelayPeer = Boolean(row?.has_peer);
  for (const key of ["name", "role", "transport", "listen", "domain", "target", "primary", "backup", "probe", "probe_host", "probe_path", "budget"]) {
    if (row?.[key] !== undefined) relayForm.elements[key].value = socketLabel(row[key]) || relayForm.elements[key].value;
  }
  relayForm.elements.selected.value = row?.configured || (method === "dual" ? "quic" : method) || "paqet";
  const known = new Map();
  for (const tunnel of tunnels.filter(tunnel => tunnel.role === "client" && tunnel.state === "active")) {
    for (const rule of tunnel.forwards) {
      const match = /^(?:0\.0\.0\.0|127\.0\.0\.1):([0-9]{1,5})$/.exec(rule.listen);
      if (match && rule.protocol === "tcp") known.set("127.0.0.1:" + match[1], tunnel.name);
    }
  }
  $("#relay-paqet-listeners").replaceChildren(...Array.from(known, ([address, name]) => new Option(name, address)));
  const automaticPrimary = !row && role === "entry" && relayForm.elements.selected.value === "paqet" && known.size === 1;
  const primaryHint = $("#relay-primary-hint");
  primaryHint.hidden = true;
  if (automaticPrimary) {
    relayForm.elements.primary.value = known.keys().next().value;
    primaryHint.textContent = "از تونل فعال روی همین میزبان وارد شد.";
    primaryHint.hidden = false;
  } else if (known.size > 1) {
    primaryHint.textContent = "نشانی تونل موردنظر را از پیشنهادها انتخاب کنید.";
    primaryHint.hidden = false;
  }
  relayForm.elements.policy.value = row?.policy || (method === "dual" ? "adaptive" : row?.automatic ? "failover" : "manual");
  relayForm.elements.name.readOnly = Boolean(row);
  relayForm.elements.role.disabled = Boolean(row);
  relayForm.elements.transport.disabled = Boolean(row);
  $("#relay-advanced-entry").open = method !== "dual";
  updateQuicOptions();
  showError("#relay-form-error");
  updateRelayForm();
  $("#relay-dialog").showModal();
}

$("#add-relay").onclick = () => openRelay();
for (const button of document.querySelectorAll("[data-open-receiver]")) {
  button.onclick = () => {
    if (currentPage !== "relays") selectPage("relays");
    openRelay(undefined, {role:"receiver"});
  };
}
$("#relay-method-back").onclick = () => {
  $("#relay-dialog").close();
  $("#create-dialog").showModal();
  create.querySelector('[name="method"]:checked').focus();
};
relayForm.oninput = updateRelayForm;
relayForm.elements.primary.addEventListener("input", () => { $("#relay-primary-hint").hidden = true; });
$("#dual-profile").onchange = async (event) => {
  const field = event.target;
  const file = field.files[0];
  const status = $("#dual-profile-status");
  dualProfile = undefined;
  dualProfileLoading = Boolean(file);
  status.textContent = file ? "در حال خواندن فایل…" : "از گیرندهٔ ترکیبی خارج دریافت کنید.";
  showError("#relay-form-error");
  try {
    const profile = await jsonFile(field);
    if (field.files[0] !== file || !profile) return;
    const {https, quic} = profile;
    if (profile.format !== "paqet-dual-v1" || https?.format !== "paqet-https-v1" || quic?.format !== "paqet-quic-v1" ||
        !https.domain || https.domain !== quic.domain || !https.port || https.port !== quic.port) {
      throw Error("فایل اتصال ترکیبی معتبر نیست.");
    }
    dualProfile = profile;
    const fields = relayForm.elements;
    fields.selected.value = quicAvailable ? "quic" : "https";
    if (!fields.primary.value && !fields.backup.value) {
      fields.probe.value = "tcp";
      fields.policy.value = quicAvailable ? "adaptive" : "manual";
    }
    status.textContent = quicAvailable ? `${https.domain} · TCP + UDP ${https.port}` : "مسیر HTTPS وارد شد. QUIC روی این میزبان در دسترس نیست.";
  } catch (error) {
    if (field.files[0] !== file) return;
    status.textContent = "فایل تازه‌ای از گیرندهٔ ترکیبی انتخاب کنید.";
    showError("#relay-form-error", error.message);
  } finally {
    if (field.files[0] === file) {
      dualProfileLoading = false;
      updateRelayForm();
    }
  }
};
for (const [selector, kind] of [["#relay-profile", "https"], ["#quic-profile", "quic"]]) {
  $(selector).onchange = async event => {
    let profile;
    showError("#relay-form-error");
    try {
      const result = await jsonFile(event.target);
      if (result && result.format !== "paqet-" + kind + "-v1") {
        throw Error("فایل از گیرندهٔ " + kind.toUpperCase() + " صادر نشده است.");
      }
      profile = result;
    } catch (error) { showError("#relay-form-error", error.message); }
    if (kind === "quic") quicProfile = profile;
    else relayProfile = profile;
    updateRelayForm();
  };
}
relayForm.onsubmit = async (event) => {
  event.preventDefault();
  if (dualProfileLoading) return;
  const button = relayForm.querySelector("[type=submit]");
  button.disabled = true;
  try {
    const fields = relayForm.elements;
    const result = await api("relays", {...Object.fromEntries(new FormData(relayForm)), action:"save",
      role:fields.role.value, policy:fields.policy.disabled ? "manual" : fields.policy.value,
      issue_certificate:fields.role.value === "receiver" && fields.issue_certificate.checked,
      transport:relayForm.elements.transport.value,
      peer:relayProfile || dualProfile?.https, keep_peer:storedRelayPeer,
      quic_peer:quicProfile || (quicAvailable ? dualProfile?.quic : undefined), keep_quic_peer:storedQuicPeer});
    $("#relay-dialog").close();
    toast(result.certificate_pending ? "درخواست صدور گواهی ثبت شد." : "مسیر ذخیره شد.");
    if (!$("#relay-method-back").hidden && currentPage !== "relays") selectPage("relays");
    if (currentPage === "relays") {
      selectPanelView($("#relays"), "routes");
      await loadRelays(true);
    }
  } catch (error) { showError("#relay-form-error", error.message); }
  finally { button.disabled = false; }
};

async function operateRelay(row, action, extra = {}) {
  showError("#relay-error");
  try {
    const result = await api("relays", {name:row.name, action, ...extra});
    if (action === "profile") downloadJson(row.name + "-" + (row.transport || "https") + "-peer.json", result);
    else await loadRelays(true);
  } catch (error) { showError("#relay-error", error.message); }
}

function addRelayInfo(container, title, detail, direction = "auto") {
  const line = document.createElement("p");
  const heading = document.createElement("strong");
  const text = document.createElement("bdi");
  heading.textContent = title + " ";
  text.dir = direction;
  text.textContent = detail;
  line.append(heading, text);
  container.append(line);
}

const openRelayDisclosures = new Set();

function relayDisclosure(row, key, title) {
  const disclosure = document.createElement("details");
  disclosure.className = "advanced relay-disclosure";
  const id = row.name + ":" + key;
  disclosure.open = openRelayDisclosures.has(id);
  const summary = document.createElement("summary");
  summary.textContent = title;
  disclosure.append(summary);
  disclosure.addEventListener("toggle", () => {
    if (disclosure.open) openRelayDisclosures.add(id);
    else openRelayDisclosures.delete(id);
  });
  return disclosure;
}

function relayCard(row, demo) {
  const card = document.createElement("article");
  card.className = "card relay-card";
  const heading = document.createElement("div");
  heading.className = "card-head";
  const title = document.createElement("h2");
  title.dir = "auto";
  title.textContent = row.name;
  heading.append(title);
  listButton(heading, "ویرایش", () => openRelay(row));
  card.append(heading);
  const body = document.createElement("div");
  body.className = "card-body relay-body";
  card.append(body);
  const status = demo ? "نمایشی" : row.online ? "شنونده فعال" : "شنونده در دسترس نیست";
  addRelayInfo(body, status, row.listen, "ltr");
  const actions = document.createElement("div");
  actions.className = "inventory-actions";
  if (row.role === "receiver") {
    const label = {dual:"گیرندهٔ QUIC و HTTPS", quic:"گیرندهٔ QUIC روی UDP", https:"گیرندهٔ HTTPS"}[row.transport] || "گیرندهٔ HTTPS";
    addRelayInfo(body, label, row.domain + " → " + socketLabel(row.target), "ltr");
    if (row.certificate) {
      const {status, expires, managed} = row.certificate;
      const label = {ready:"معتبر", expired:"منقضی", invalid:"نیازمند بررسی", missing:"پیدا نشد"}[status];
      const expiry = expires ? " · انقضا " + new Date(expires).toLocaleDateString("fa-IR") : "";
      addRelayInfo(body, "گواهی TLS", label + expiry + (managed ? " · تحت مدیریت Certbot" : ""));
    }
    listButton(actions, "دریافت فایل اتصال", () => operateRelay(row, "profile"));
  } else {
    addRelayInfo(body, "مسیر فعال", routeNames[row.selected] + " · " + (policyNames[row.policy] || policyNames.manual));
    if (row.fallback) {
      addRelayInfo(body, "آخرین استفاده از مسیر جایگزین", routeNames[row.fallback.from] + " → " + routeNames[row.fallback.to] + " · " +
        new Date(row.fallback.time * 1000).toLocaleTimeString("fa-IR"));
    }
    if (row.switched) {
      const reason = {failure:"خرابی مسیر", quality:"بهبود پایدار کیفیت", manual:"انتخاب دستی"}[row.switch_reason];
      addRelayInfo(body, "آخرین جابه‌جایی", new Date(row.switched * 1000).toLocaleString("fa-IR") + (reason ? " · " + reason : ""));
    }
    const used = (row.bytes / 1073741824).toFixed(3);
    const forecast = row.projected_days == null ? "" : row.projected_days <= new Date().getUTCDate()
      ? " · با نرخ فعلی در محدودهٔ روز جاری یا زودتر" : " · برآورد روز " + digits.format(Math.ceil(row.projected_days)) + " از ابتدای دوره";
    addRelayInfo(body, "مصرف ماه UTC " + row.month, used + " GiB" +
      (row.budget ? " / " + row.budget + " GiB" + (Number(used) >= row.budget ? " · سقف رد شد" : forecast) : ""));
    addRelayInfo(body, "اتصال‌های باز", digits.format(row.connections));
    const list = document.createElement("ul");
    list.className = "admin-list route-tests";
    for (const route of row.routes) {
      const result = row.tests[route];
      const comparison = row.comparison?.results?.[route];
      const status = result ? (result.ok ? result.ms + " ms" : "خطا") + " · " +
        new Date(result.time * 1000).toLocaleTimeString("fa-IR") : "در انتظار پایش";
      const entry = listEntry(list, routeNames[route], status);
      entry.classList.toggle("active-route", row.selected === route);
      const quality = row.quality?.[route];
      if (quality && row.policy === "adaptive") addRelayInfo(entry, "کیفیت اخیر",
        digits.format(quality.successes) + " پاسخ از " + digits.format(quality.samples) + " آزمون" +
        (quality.median_ms == null ? "" : " · میانهٔ پاسخ " + quality.median_ms + " ms"));
      if (comparison) addRelayInfo(entry, "مقایسه", comparison.ok + "/" + comparison.total + " پاسخ · " +
        (comparison.p50_ms == null ? "—" : comparison.p50_ms + " ms") + " · بار آزمون " + comparison.load_bytes + " B");
      if (row.selected !== route) listButton(entry, "اعمال برای اتصال‌های جدید", () => operateRelay(row, "select", {route}));
    }
    const checks = relayDisclosure(row, "checks", "آزمون‌ها و انتخاب مسیر");
    checks.append(list);
    body.append(checks);
    if (row.routes.length > 1 && !demo) {
      if (row.comparison?.status === "running") addRelayInfo(body, "مقایسه", "در حال اجرا");
      else listButton(actions, "مقایسهٔ مسیرها", () => operateRelay(row, "compare"));
      if (row.comparison?.status === "error") addRelayInfo(body, "مقایسه", "اندازه‌گیری ناموفق بود.");
    }
    if (row.history.length) {
      const history = relayDisclosure(row, "history", "نتایج اخیر پایش");
      for (const item of row.history.slice(-12).reverse()) {
        addRelayInfo(history, new Date(item.time * 1000).toLocaleTimeString("fa-IR"),
          Object.entries(item.tests).map(([route, result]) => routeNames[route] + " · " + (result.ok ? result.ms + " ms" : "خطا")).join(" | "));
      }
      body.append(history);
    }
  }
  if (actions.children.length) body.append(actions);
  const maintenance = relayDisclosure(row, "maintenance", "نگهداری مسیر");
  const controls = document.createElement("div");
  controls.className = "inventory-actions";
  listButton(controls, "حذف مسیر", async () => {
    if (await confirmAction("شنوندهٔ این مسیر بسته شود؟", {ok:"حذف", danger:true})) await operateRelay(row, "remove");
  });
  maintenance.append(controls);
  body.append(maintenance);
  return card;
}

let lastRelays;
let relayReport;
function renderRelayList() {
  if (!relayReport) return;
  const query = $("#relay-search").value.trim().toLowerCase();
  const role = $("#relay-role-filter").value;
  const rows = relayReport.rows.filter(row => (!role || row.role === role) &&
    [row.name, row.domain, row.listen].join(" ").toLowerCase().includes(query));
  const list = $("#relay-list");
  list.replaceChildren(...rows.map(row => relayCard(row, relayReport.demo)));
  if (!rows.length) addRelayInfo(list, relayReport.rows.length ? "مسیری با این فیلترها پیدا نشد." : "هنوز مسیری ثبت نشده است.", "");
}
$("#relay-search").oninput = $("#relay-role-filter").onchange = renderRelayList;
async function loadRelays(force = false) {
  if (relayLoading || $("#relays").hidden || $("#relays-routes").hidden) return;
  relayLoading = true;
  try {
    const data = await api("relays");
    updateTransportAvailability(data.quic);
    $("#quic-install-hint").hidden = quicAvailable;
    const job = data.certificate_job;
    const progress = $("#certificate-job");
    progress.hidden = !job;
    const message = job && {
      running:"در حال صدور گواهی و راه‌اندازی گیرنده. می‌توانید این صفحه را ببندید.",
      done:"گواهی معتبر نصب شد و گیرنده آماده است.",
      error:job.error,
    }[job.status];
    const summary = job ? job.domain + " · " + message : "";
    if (progress.textContent !== summary) progress.textContent = summary;
    progress.classList.toggle("error", job?.status === "error");
    const hash = JSON.stringify(data);
    relayReport = data;
    if (hash === lastRelays || (!force && $("#relay-list").contains(document.activeElement))) return;
    lastRelays = hash;
    renderRelayList();
  } catch (error) { showError("#relay-error", error.message); }
  finally { relayLoading = false; }
}
setInterval(() => { if (!document.hidden && !$("#workspace").hidden) loadRelays(); }, 5000);

let historyName;
let historyRevision;
async function loadHistory() {
  const {entries, revision} = await api("tunnels/" + historyName + "/history");
  historyRevision = revision;
  const list = $("#history-list");
  list.replaceChildren();
  if (!entries.length) listEntry(list, "هنوز نسخه‌ای ثبت نشده است.");
  for (const point of entries) {
    const row = listEntry(list, [point.group || "ویرایش محلی", new Date(point.time * 1000).toLocaleString("fa-IR")].join(" · "), point.revision.slice(0, 12));
    const data = {id:point.id, point:point.revision, revision:historyRevision};
    listButton(row, "نمایش تفاوت", async () => {
      try {
        const {diff} = await api("tunnels/" + historyName + "/history", {...data, action:"diff"});
        const output = $("#history-diff");
        output.textContent = diff || "تفاوتی در فیلدهای قابل نمایش وجود ندارد.";
        output.hidden = false;
      } catch (error) { showError("#history-error", error.message); }
    });
    listButton(row, "بازیابی نسخه", async () => {
      if (!await confirmAction("این نسخه بازیابی شود؟ سرویس فعال دوباره راه‌اندازی خواهد شد.", {ok:"بازیابی"})) return;
      try {
        await api("tunnels/" + historyName + "/history", {...data, action:"restore"});
        $("#history-diff").hidden = true;
        await loadHistory();
        await refresh();
        toast("نسخه بازیابی شد.");
      } catch (error) { showError("#history-error", error.message); }
    });
  }
}
$("#config-history").onclick = async () => {
  historyName = selected;
  $("#checkpoint-form").reset();
  $("#checkpoint-peer").value = "";
  $("#checkpoint-comparison").hidden = $("#history-diff").hidden = true;
  showError("#history-error");
  try { await loadHistory(); $("#history-dialog").showModal(); }
  catch (error) { showError("#detail-error", error.message); }
};
$("#checkpoint-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
    await api("tunnels/" + historyName + "/history", {action:"checkpoint", group:form.elements.group.value});
      await loadHistory();
    toast("نقطهٔ بازیابی ثبت شد.");
  } catch (error) { showError("#history-error", error.message); }
};

$("#preview-yaml").onclick = async () => {
  try {
    const {diff} = await api("tunnels/" + yamlForm.elements.name.value + "/history",
      {action:"preview", yaml:yamlForm.elements.yaml.value});
    const output = $("#yaml-diff");
    output.textContent = diff || "تفاوتی در فیلدهای قابل نمایش وجود ندارد.";
    output.hidden = false;
  } catch (error) { showError("#yaml-error", error.message); }
};

const rotationForm = $("#rotation-form");
let rotationTunnel, rotationRevision;
$("#config-rotation").onclick = async () => {
  const tunnel = tunnels.find(row => row.name === selected);
  if (!tunnel) return;
  try {
    const result = await api("tunnels/" + tunnel.name + "/history");
    rotationTunnel = tunnel;
    rotationRevision = result.revision;
    rotationForm.reset();
    const server = tunnel.role === "server";
    $("#rotation-forward-label").hidden = $("#rotation-file-label").hidden = server;
    $("#rotation-profile").required = !server;
    rotationForm.elements.forward.replaceChildren(...tunnel.forwards.filter(rule => rule.protocol === "tcp")
      .map(rule => new Option(rule.listen + " → " + rule.target, rule.listen)));
    $("#rotation-help").textContent = server
      ? "یک نام و پورت تازه وارد کنید. فایل خروجی را از طریق نشست مدیریتی به پنل کلاینت بدهید."
      : "فایل سرور را وارد کنید. پس از آزمون، ورودی loopback تازه را در بخش مسیرها به‌عنوان Paqet آماده‌به‌کار انتخاب کنید.";
    $("#rotation-result").hidden = true;
    showError("#rotation-error");
    $("#rotation-dialog").showModal();
  } catch (error) { showError("#detail-error", error.message); }
};
rotationForm.onsubmit = async event => {
  event.preventDefault();
  const button = rotationForm.querySelector("[type=submit]");
  button.disabled = true;
  try {
    const profile = await jsonFile($("#rotation-profile"));
    const result = await api("tunnels/" + rotationTunnel.name + "/rotation",
      {...Object.fromEntries(new FormData(rotationForm)), revision:rotationRevision, profile});
    if (result.profile) downloadJson(result.name + "-rotation.json", result.profile);
    $("#rotation-result").textContent = result.listen ? "ورودی تازه " + result.listen : "فایل گردش کلید آماده شد.";
    $("#rotation-result").hidden = false;
    await refresh();
  } catch (error) { showError("#rotation-error", error.message); }
  finally { button.disabled = false; }
};

let supportReport;
$("#share-diagnostic").onclick = async () => {
  try {
    supportReport = await api("tunnels/" + selected + "/diagnostic");
    $("#support-text").textContent = JSON.stringify(supportReport, null, 2);
    $("#support-dialog").showModal();
  } catch (error) { showError("#detail-error", error.message); }
};
$("#download-support").onclick = () => { if (supportReport) downloadJson("paqet-diagnostic.json", supportReport); };

function renderForwardPreview(selector, rows, server) {
  const output = $(selector);
  output.textContent = rows.map(([from, to]) => [from, server, to].join(" → ")).join("\n");
  output.hidden = !rows.length;
}

function updateCreatePreview() {
  const server = (create.elements.remote.value || "IPv4") + ":" + (create.elements.port.value || "KCP");
  const rows = Array.from($("#forward-rows").children, row => {
    const field = key => row.querySelector("[data-field=" + key + "]").value;
    return [field("listen_ip") + ":" + (field("listen") || "?"), field("target_ip") + ":" + (field("target") || "?")];
  });
  renderForwardPreview("#create-route-preview", rows, server);
}
create.addEventListener("input", updateCreatePreview);

function updateEditPreview() {
  const rows = Array.from($("#edit-forward-rows").children,
    row => [row.querySelector("[name=listen]").value, row.querySelector("[name=target]").value]);
  renderForwardPreview("#edit-route-preview", rows, tunnels.find(row => row.name === selected)?.endpoint || "Paqet");
}
$("#edit-forward-rows").addEventListener("input", updateEditPreview);

async function checkpointReceipt(group) {
  return api("tunnels/" + historyName + "/history", {action:"receipt", group});
}
$("#checkpoint-receipt").onclick = async () => {
  const group = $("#checkpoint-form").elements.group;
  if (!group.reportValidity()) return;
  try { downloadJson(group.value + "-status.json", await checkpointReceipt(group.value)); }
  catch (error) { showError("#history-error", error.message); }
};
$("#checkpoint-peer").onchange = async (event) => {
  const output = $("#checkpoint-comparison");
  output.hidden = true;
  showError("#history-error");
  try {
    const peer = await jsonFile(event.target);
    if (!peer) return;
    const status = {changed:"تغییر کرده", at_checkpoint:"در نسخهٔ نقطهٔ بازیابی"};
    if (peer.format !== "paqet-checkpoint-v1" || !Object.hasOwn(status, peer.status) ||
        !["server", "client"].includes(peer.role)) throw Error("فایل وضعیت معتبر نیست.");
    const current = await checkpointReceipt(peer.group);
    if (peer.role === current.role) throw Error("فایل باید از سمت دیگر تونل صادر شده باشد.");
    output.textContent = "شناسهٔ " + current.group + " · این میزبان " + status[current.status] +
      " · میزبان مقابل در زمان صدور فایل " + status[peer.status];
    output.hidden = false;
  } catch (error) { showError("#history-error", error.message); }
};

const recoveryDialog = $("#recovery-dialog");
const recoveryForm = $("#recovery-form");
let recoveryExport, recoveryDraft;

function clearRecoveryPreview() {
  recoveryDraft = undefined;
  $("#recovery-apply").hidden = $("#recovery-summary").hidden = true;
}

function openRecovery(name) {
  recoveryExport = name;
  recoveryForm.reset();
  clearRecoveryPreview();
  showError("#recovery-error");
  $("#recovery-title").textContent = name ? "دریافت فایل بازیابی" : "بازیابی تونل ایران";
  $("#recovery-description").textContent = name
    ? "فایل رمزگذاری‌شده شامل تنظیمات اتصال و کلید مشترک است. فایل و عبارت بازیابی را جداگانه ذخیره کنید. برای انتقال عبارت از نشست مدیریتی روی SSH استفاده کنید."
    : "فایل و عبارت بازیابی را وارد کنید. پنل مسیر به سرور خارج و پورت‌های ورودی را بررسی می‌کند. عبارت بازیابی را از طریق نشست مدیریتی روی SSH وارد کنید.";
  $("#recovery-file-label").hidden = $("#recovery-name-label").hidden = Boolean(name);
  recoveryForm.elements.bundle.required = !name;
  recoveryForm.elements.name.disabled = Boolean(name);
  labelButton($("#recovery-submit"), name ? "دریافت فایل رمزگذاری‌شده" : "پیش‌بررسی روی این میزبان", name ? "download" : "radar");
  recoveryDialog.showModal();
}

$("#open-recovery").onclick = () => openRecovery();
$("#export-recovery").onclick = () => openRecovery(selected);
recoveryForm.oninput = clearRecoveryPreview;
recoveryDialog.onclose = () => {
  recoveryForm.reset();
  clearRecoveryPreview();
};

function renderRecovery(result) {
  const facts = $("#recovery-facts");
  facts.replaceChildren();
  for (const [label, value] of [
    ["نام تونل تازه", result.name], ["کلاینت قبلی", result.source], ["مقصد خارج", result.remote],
    ["رابط خروجی", result.interface], ["IPv4 محلی تشخیص‌داده‌شده", result.local],
  ]) {
    const item = document.createElement("div");
    const title = document.createElement("dt");
    const detail = document.createElement("dd");
    title.textContent = label;
    detail.dir = "ltr";
    detail.textContent = value;
    item.append(title, detail);
    facts.append(item);
  }
  $("#recovery-listeners").replaceChildren(...result.listeners.map(row => {
    const line = document.createElement("li");
    const listener = row.listen === row.original ? row.listen : row.original + " ⇒ " + row.listen;
    line.textContent = row.protocol.toUpperCase() + " · " + listener + (row.target ? " → " + row.target : " · SOCKS5");
    return line;
  }));
  $("#recovery-summary").hidden = $("#recovery-apply").hidden = false;
}

async function recoveryOperation(callback) {
  const controls = [...recoveryForm.elements];
  const disabled = controls.map(field => field.disabled);
  controls.forEach(field => field.disabled = true);
  showError("#recovery-error");
  try { await callback(); }
  catch (error) { showError("#recovery-error", error.message); }
  finally { controls.forEach((field, i) => field.disabled = disabled[i]); }
}

recoveryForm.onsubmit = async event => {
  event.preventDefault();
  await recoveryOperation(async () => {
    const {password, bundle, name} = recoveryForm.elements;
    if (recoveryExport) {
      const encrypted = await api("recovery", {action:"export", name:recoveryExport, password:password.value});
      downloadJson(recoveryExport + "-recovery.json", encrypted);
      recoveryDialog.close();
      toast("فایل بازیابی رمزگذاری‌شده دریافت شد.");
      return;
    }
    clearRecoveryPreview();
    const file = bundle.files[0];
    if (!file || file.size > 400000) throw Error("فایل بازیابی معتبر نیست یا حجم آن زیاد است.");
    const data = {bundle:JSON.parse(await file.text()), name:name.value, password:password.value};
    const result = await api("recovery", {...data, action:"preview"});
    recoveryDraft = {bundle:data.bundle, name:result.name, preview:result.preview};
    renderRecovery(result);
  });
};

$("#recovery-apply").onclick = async () => {
  if (!recoveryDraft) return;
  await recoveryOperation(async () => {
    const result = await api("recovery", {...recoveryDraft, action:"restore",
      password:recoveryForm.elements.password.value});
    recoveryDialog.close();
    await refresh();
    toast(result.demo ? "بازیابی نمایشی انجام شد." : "تونل «" + result.name + "» ساخته و فعال شد.");
    if (tunnels.some(row => row.name === result.name)) openDetails(result.name);
  });
};
recoveryDialog.addEventListener("cancel", event => {
  if ($("#recovery-submit").disabled) event.preventDefault();
});

const updateCheck = $("#check-updates");
const quickUpdate = $("#quick-panel-update");
const pendingUpdateKey = "paqet-update-base-revision";
let updateModel;
let updateLoading = false;
let updateSubmitting = false;
let displayedChanges = "";

const pullPhases = {
  queued:"نصب در صف اجراست.",
  download:"نسخهٔ تأییدشده از GitHub دریافت و بررسی می‌شود.",
  install:"نصب نسخه و بررسی پاسخ پنل در حال انجام است.",
  rollback:"بازیابی فایل‌های نسخهٔ قبلی در حال انجام است.",
  complete:"نسخهٔ جدید نصب شد.",
  download_failed:"دانلود نسخه ناموفق بود. دسترسی سرور به GitHub را بررسی کنید.",
  backup_failed:"تهیهٔ نسخهٔ پشتیبان از فایل‌های پنل ناموفق بود.",
  schedule:"سرویس نصب شروع نشد.",
  busy:"نصب دیگری روی همین سرور در حال اجراست.",
  changed:"نسخهٔ محلی یا شاخهٔ GitHub تغییر کرد. دوباره بررسی کنید.",
  diverged:"شاخهٔ GitHub نسخهٔ نصب‌شده را در تاریخچهٔ خود ندارد.",
  rolled_back:"نصب ناموفق بود و پاسخ رابط نسخهٔ قبلی پس از بازیابی تأیید شد.",
  rollback_failed:"نصب ناموفق بود و پاسخ پنل پس از بازیابی تأیید نشد. گزارش systemd را بررسی کنید.",
  interrupted:"فرایند نصب متوقف شده است. گزارش systemd را بررسی کنید.",
};

function shortVersion(element, sha, empty) {
  element.textContent = sha ? sha.slice(0, 12) : empty;
  element.title = sha || "";
  element.classList.toggle("version-sha", Boolean(sha));
}

function renderChanges(model) {
  const {check, repo} = model;
  const repository = "https://github.com/" + repo;
  $("#update-source").href = repository;
  $("#update-source").hidden = false;
  if (check.status === "checking" || check.status === "idle") {
    $("#update-changes-note").textContent = "تغییرات پس از بررسی GitHub نمایش داده می‌شوند.";
  } else if (check.status === "current") {
    $("#update-changes-note").textContent = "آخرین تغییرات نسخهٔ نصب‌شده";
  } else if (check.status === "error") {
    $("#update-changes-note").textContent = "برای دریافت فهرست تغییرات دوباره بررسی کنید.";
  } else {
    $("#update-changes-note").textContent = check.limited || !check.base ?
      "آخرین تغییرات در شاخهٔ main" : "تغییرات جدید پس از نسخهٔ نصب‌شده";
  }
  const changes = check.changes || [];
  const next = JSON.stringify(changes);
  if (displayedChanges === next) return;
  displayedChanges = next;
  const rows = changes.map(change => {
    const row = document.createElement("li");
    const title = document.createElement("strong");
    title.dir = "auto";
    title.textContent = change.title;
    const meta = document.createElement("div");
    meta.className = "update-change-meta";
    const time = document.createElement("time");
    time.dateTime = change.date;
    time.textContent = new Date(change.date).toLocaleDateString("fa-IR");
    const revisionLink = document.createElement("a");
    revisionLink.href = repository + "/commit/" + change.sha;
    revisionLink.target = "_blank";
    revisionLink.rel = "noopener noreferrer";
    revisionLink.dir = "ltr";
    revisionLink.textContent = change.sha.slice(0, 7);
    meta.append(time, revisionLink);
    row.append(title, meta);
    if (change.body) {
      const details = document.createElement("details");
      const label = document.createElement("summary");
      label.textContent = "جزئیات تغییر";
      const text = document.createElement("p");
      text.dir = "auto";
      text.textContent = change.body;
      details.append(label, text);
      row.append(details);
    }
    return row;
  });
  $("#update-changes").replaceChildren(...rows);
}

function renderUpdates(model) {
  updateModel = model;
  const {installed, check, installation, demo} = model;
  const checking = check.status === "checking";
  const running = installation.status === "running";
  const busy = checking || running || updateSubmitting;
  updateCheck.disabled = busy;
  updateCheck.setAttribute("aria-busy", String(busy));
  updateCheck.classList.toggle("working", busy);
  const buttonLabel = checking ? "در حال بررسی…" : running ? "در حال نصب…" :
    demo ? "بررسی به‌روزرسانی" : "بررسی و نصب به‌روزرسانی";
  if (updateCheck.textContent.trim() !== buttonLabel) labelButton(updateCheck, buttonLabel, busy ? "refresh" : "download");
  $("#update-restart-note").textContent = demo ? "در نسخهٔ نمایشی می‌توانید تغییرات GitHub را بررسی کنید." :
    "در صورت وجود نسخهٔ تازه، نصب فوراً شروع می‌شود و پنل دوباره راه‌اندازی می‌شود.";
  shortVersion($("#update-installed"), installed, "ثبت نشده");
  shortVersion($("#update-latest"), check.latest || (installation.status === "done" ? installed : null), "—");
  $("#update-checked").textContent = check.checked ? new Date(check.checked * 1000).toLocaleString("fa-IR") : "—";

  const recentInstallError = installation.status === "error" &&
    (check.status === "idle" || installation.time >= check.checked);
  const installedNow = installation.status === "done" && installation.revision === installed &&
    (check.status === "idle" || installation.time >= check.checked);
  let status = "idle";
  let text = "برای بررسی نسخهٔ جدید، دکمهٔ بالا را بزنید.";
  if (running) {
    status = "working";
    text = pullPhases[installation.phase] || "در حال نصب نسخهٔ جدید…";
  } else if (checking || updateSubmitting) {
    status = "working";
    text = "در حال بررسی شاخهٔ main و دریافت تغییرات از GitHub…";
  } else if (check.install_error || recentInstallError || check.status === "error") {
    status = "error";
    text = check.install_error || (recentInstallError ? pullPhases[installation.phase] : check.error) ||
      "وضعیت به‌روزرسانی را دوباره بررسی کنید.";
  } else if (installedNow) {
    status = "ok";
    text = "نسخهٔ جدید نصب شد.";
  } else if (check.status === "current") {
    status = "ok";
    text = "پنل به‌روز است.";
  } else if (check.status === "available" && demo) {
    text = "نسخهٔ جدید در GitHub موجود است. نصب در حالت نمایشی غیرفعال است.";
  }
  const message = $("#update-status");
  if (message.textContent !== text) message.textContent = text;
  const feedback = message.parentElement;
  if (feedback.dataset.state !== status) {
    feedback.dataset.state = status;
    $("#update-indicator").innerHTML = icon({working:"refresh", ok:"check", error:"alert", idle:"activity"}[status]);
  }
  renderChanges(model);

  try {
    const base = sessionStorage.getItem(pendingUpdateKey);
    if (base && !busy) {
      sessionStorage.removeItem(pendingUpdateKey);
      if (installedNow && base !== installed) location.reload();
    }
  } catch { /* status is still available without browser storage */ }
}

async function loadUpdates() {
  if (updateLoading || updateSubmitting || $("#updates").hidden || $("#workspace").hidden) return;
  updateLoading = true;
  try { renderUpdates(await api("updates")); }
  catch (error) {
    if (updateModel?.installation.status !== "running") showError("#update-error", error.message);
  } finally { updateLoading = false; }
}

async function startUpdate(openPage = false) {
  if (updateSubmitting || updateModel?.check.status === "checking" || updateModel?.installation.status === "running") {
    if (openPage) {
      selectPage("updates");
      selectPanelView($("#updates"), "status");
    }
    return;
  }
  updateSubmitting = true;
  updateCheck.disabled = true;
  if (openPage) {
    selectPage("updates");
    selectPanelView($("#updates"), "status");
    $("#update-status").focus();
  }
  showError("#update-error");
  const message = $("#update-status");
  message.textContent = "در حال بررسی به‌روزرسانی…";
  try {
    updateModel = await api("updates", {action:"check-and-install"});
    if (!updateModel.demo) {
      try { sessionStorage.setItem(pendingUpdateKey, updateModel.installed || "unknown"); }
      catch { /* browser storage disabled */ }
    }
  } catch (error) {
    showError("#update-error", error.message);
  } finally {
    updateSubmitting = false;
    if (updateModel) renderUpdates(updateModel);
    else updateCheck.disabled = false;
  }
}

updateCheck.onclick = () => startUpdate();
quickUpdate.onclick = () => startUpdate(true);

setInterval(() => { if (!document.hidden) loadUpdates(); }, 3000);


const dnsSettings = $("#dns-settings");
const dnsCustomerForm = $("#dns-customer-form");
let dnsReport;
let dnsCustomerID;
let dnsPeer;
let dnsBackupPeer;
let dnsTunnelNames = [];
let dnsCatalogTab = "games";

const dnsPage = $("#gaming-dns");
const dnsNav = $(".dns-workspace-nav");
let dnsTab;
let dnsRefreshing = false;
let dnsChecking = false;

function selectDNSTab(tab, {moveFocus = false} = {}) {
  const button = dnsNav.querySelector(`[data-dns-tab="${tab}"]`);
  if (!button || button.hidden) return;
  const previous = dnsNav.querySelector('[aria-current="page"]');
  dnsTab = tab;
  for (const candidate of dnsNav.querySelectorAll("[data-dns-tab]")) {
    if (candidate === button) candidate.setAttribute("aria-current", "page");
    else candidate.removeAttribute("aria-current");
  }
  for (const panel of dnsPage.querySelectorAll("[data-dns-view]")) {
    panel.hidden = panel.dataset.dnsView !== tab;
  }
  animateWorkspaceTabs(dnsNav, previous, button);
  if (moveFocus) {
    button.focus({preventScroll:true});
    dnsNav.scrollIntoView({block:"start"});
  }
}

dnsPage.addEventListener("click", event => {
  const button = event.target.closest("[data-dns-open], [data-dns-tab]");
  if (!button) return;
  const tab = button.dataset.dnsOpen || button.dataset.dnsTab;
  selectDNSTab(tab, {moveFocus:Boolean(button.dataset.dnsOpen)});
  if (tab !== "settings") loadGamingDNS(false);
});
dnsSettings.addEventListener("invalid", event => {
  for (let group = event.target.closest("details"); group; group = group.parentElement.closest("details")) {
    group.open = true;
  }
}, true);

function filterDNSCatalog() {
  const search = normalizeGameSearch($("#dns-catalog-search").value);
  const selectedOnly = $("#dns-catalog-selected").checked;
  const options = $("#dns-presets");
  let visible = 0;
  for (const section of options.querySelectorAll(".dns-catalog-group")) {
    const show = (section.dataset.group === "web") === (dnsCatalogTab === "web");
    let matches = 0;
    for (const field of section.querySelectorAll("label")) {
      field.hidden = !field.dataset.search.includes(search) || (selectedOnly && !field.querySelector("input").checked);
      if (!field.hidden) matches++;
    }
    section.hidden = !show || matches === 0;
    if (show) visible += matches;
  }
  $("#dns-catalog-empty").hidden = visible > 0;
  $("#dns-selection-count").textContent = digits.format(options.querySelectorAll("input:checked").length) + " بستهٔ انتخاب‌شده";
}

function renderDNSCatalog(services, groups, enabled) {
  const sections = new Map();
  for (const {id, label, domains, group, exact, support, aliases} of services) {
    if (!sections.has(group)) {
      const section = document.createElement("section");
      section.className = "dns-catalog-group";
      section.dataset.group = group;
      const title = document.createElement("h3");
      title.textContent = groups[group];
      const list = document.createElement("div");
      list.className = "dns-catalog-options";
      section.append(title, list);
      sections.set(group, section);
    }
    const field = document.createElement("label");
    field.dataset.search = normalizeGameSearch([label, id, ...domains, ...(aliases || [])].join(" "));
    field.title = domains.join(", ");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.name = "services";
    check.value = id;
    check.checked = enabled.includes(id);
    field.append(check, label);
    if (exact) field.title = "دامنه‌های دقیق HTTPS · " + field.title;
    if (support) {
      const link = document.createElement("a");
      link.href = support;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "راهنمای شبکه";
      link.addEventListener("click", event => event.stopPropagation());
      field.append(link);
    }
    sections.get(group).lastElementChild.append(field);
  }
  $("#dns-presets").replaceChildren(...sections.values());
  filterDNSCatalog();
}

for (const tab of document.querySelectorAll("[data-dns-catalog]")) {
  tab.onclick = () => {
    dnsCatalogTab = tab.dataset.dnsCatalog;
    document.querySelectorAll("[data-dns-catalog]").forEach(button => button.setAttribute("aria-pressed", String(button === tab)));
    filterDNSCatalog();
  };
}
$("#dns-catalog-search").oninput = $("#dns-presets").onchange = $("#dns-catalog-selected").onchange = filterDNSCatalog;

function renderDNSMode() {
  const {mode, tunnel, link_port: port, backup_enabled, backup_tunnel, backup_link_port} = dnsSettings.elements;
  const origin = mode.value === "origin";
  const entry = mode.value === "entry";
  dnsSettings.querySelectorAll(".dns-client-only").forEach(element => { element.hidden = origin; });
  $("#dns-origin-port").hidden = !origin;
  $("#dns-game-fields").hidden = !entry && !origin;
  $("#dns-watch-sites").hidden = !entry || !dnsSettings.elements.custom_https.checked;
  $("#dns-custom-mode").textContent = origin ?
    "گیرنده به ورودی‌های جفت‌شده اجازه می‌دهد مقصدهای HTTPS عمومی را طبق قواعد ورودی باز کنند." :
    "برای سایت‌های دستی در حالت Paqet، این گزینه را روی ورودی و تمام گیرنده‌های مورد استفاده فعال کنید.";
  $("#dns-tunnel-fields").hidden = !entry;
  const split = entry && dnsSettings.elements.dns_path.value === "split";
  $("#dns-upstream-field").hidden = entry && !split;
  $("#dns-tunnel-domains").hidden = !split;
  $("#dns-link-port").hidden = Boolean(tunnel.value);
  port.disabled = !entry || Boolean(tunnel.value);
  port.required = !port.disabled;
  $("#dns-backup-fields").hidden = !backup_enabled.checked;
  $("#dns-backup-port").hidden = Boolean(backup_tunnel.value);
  backup_link_port.disabled = !entry || !backup_enabled.checked || Boolean(backup_tunnel.value);
  backup_link_port.required = !backup_link_port.disabled;
  $("#dns-mode-hint").textContent = origin ? "گیرنده روی loopback خارج باز می‌شود. از فایل اتصال در پنل ایران استفاده کنید." :
    split ? "DNS عمومی از بالادست رمزنگاری‌شدهٔ همین ورودی پاسخ می‌گیرد. دامنه‌های منتخب از خارج پاسخ می‌گیرند." :
    entry ? "مشتری به IP ایران وصل می‌شود. پاسخ DNS و HTTPS انتخابی از تونل فعلی عبور می‌کند." :
      "DNS و دروازهٔ HTTPS روی همین میزبان اجرا می‌شوند.";
  $("#dns-export").hidden = !origin || !(dnsReport?.settings.mode === "origin" && dnsReport.settings.enabled);
}
for (const name of ["mode", "dns_path", "tunnel", "backup_enabled", "backup_tunnel", "custom_https"]) dnsSettings.elements[name].onchange = renderDNSMode;

const dnsRouteNames = {primary:"گیرندهٔ اصلی", backup:"گیرندهٔ پشتیبان", cloudflare:"Cloudflare", quad9:"Quad9", quad9_alt:"Quad9 · نشانی دوم"};
function renderDNSPerformance(data) {
  const cache = data.cache;
  const metrics = $("#dns-cache-stats");
  metrics.replaceChildren();
  for (const [label, value] of [
    ["ورودی‌های کش", digits.format(cache.entries) + " / " + digits.format(cache.capacity)],
    ["پاسخ از کش", digits.format(cache.hit + cache.negative_hit)], ["پاسخ موقت", digits.format(cache.stale)],
    ["درخواست ادغام‌شده", digits.format(cache.shared)], ["تازه‌سازی پیش‌دستانه", digits.format(cache.prefetch)],
    ["در حال بررسی", digits.format(cache.pending)], ["حذف به علت پر شدن کش", digits.format(cache.evicted)],
    ["درخواست در ظرفیت کامل", digits.format(cache.overload)],
  ]) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const detail = document.createElement("dd");
    term.textContent = label;
    detail.textContent = value;
    row.append(term, detail);
    metrics.append(row);
  }
  const routes = $("#dns-route-stats");
  routes.replaceChildren();
  for (const route of data.routing.routes) {
    const channels = route.port ? [["dns", "DNS"], ["https", "HTTPS"]] : [["dns", "DNS"]];
    if (route.port && data.settings.game_rules?.length) channels.push(["game", "برقراری UDP"]);
    const card = document.createElement("li");
    const title = document.createElement("strong");
    title.textContent = dnsRouteNames[route.name] + (route.tunnel ? " · " + route.tunnel : "");
    card.append(title);
    for (const [kind, label] of channels) {
      const state = route[kind];
      const row = document.createElement("div");
      const heading = document.createElement("b");
      const detail = document.createElement("span");
      heading.textContent = label;
      if (state.cooldown) heading.append(" · وقفهٔ موقت");
      else if (data.routing.last[kind] === route.name) heading.append(" · آخرین مسیر");
      detail.textContent = state.median_ms === null ? "هنوز پاسخ موفقی ثبت نشده" :
        "میانه " + digits.format(state.median_ms) + " و صدک ۹۵ " + digits.format(state.p95_ms) + " میلی‌ثانیه";
      detail.append(" · " + digits.format(state.ok) + " موفق، " + digits.format(state.fail) + " ناموفق");
      row.append(heading, detail);
      card.append(row);
    }
    routes.append(card);
  }
}

function renderDNSCertificate(job) {
  const status = $("#dns-certificate-result");
  status.hidden = !job;
  status.textContent = job ? {running:"در حال دریافت گواهی…", ready:"گواهی آماده است. تنظیمات را ذخیره کنید.", error:job.error}[job.status] : "";
  $("#dns-certificate").disabled = job?.status === "running";
}

function renderDNSCheck(report) {
  $("#dns-check-empty").hidden = Boolean(report) || dnsChecking;
  if (dnsChecking) return;
  if (!report) {
    showError("#dns-check-result");
    return;
  }
  const time = new Date(report.checked_at * 1000).toLocaleTimeString("fa-IR");
  const upstream = report.dns_tests?.map(test => (test.path === "local" ? "DNS از همین میزبان" : "DNS از گیرندهٔ خارج") +
    (test.ok ? " · " + test.ms + " ms" : " · پاسخ معتبر دریافت نشد")).join("\n") || (report.upstream ? "پاسخ معتبر DNS · " + report.ms + " ms" : "پاسخ معتبر DNS دریافت نشد.");
  const routes = report.link_tests.map(test => {
    const status = test.ok ? "پاسخ از تونل · " + test.ms + " ms" : "پاسخ نداد";
    const missing = test.missing.length ? " · بسته‌های غیرفعال " + test.missing.join("، ") : "";
    return dnsRouteNames[test.name] + " · " + status + missing;
  });
  const listeners = report.listeners.map(listener => listener.protocol.toUpperCase() + ":" + listener.port +
    " · " + (listener.ready ? "در حال شنود" : "متوقف"));
  showError("#dns-check-result", [time + " · " + upstream, ...routes, listeners.join(" | "),
    "نشانی‌های میزبان " + (report.addresses.join("، ") || "—"), report.error].filter(Boolean).join("\n"));
}

function renderDNSHealth(data) {
  const {health, settings} = data;
  const {dns, listeners, last_check: last} = health;
  $("#dns-kpi-queries").textContent = digits.format(dns.total);
  $("#dns-kpi-errors").textContent = digits.format(dns.errors);
  $("#dns-kpi-latency").textContent = dns.p95_ms === null ? "—" : digits.format(dns.p95_ms) + " ms";
  $("#dns-kpi-expiry").textContent = digits.format(health.expiring);
  $("#dns-kpi-expiry").closest("div").hidden = settings.mode === "origin";
  const failed = listeners.some(listener => !listener.ready);
  const note = last ? (last.upstream ? "آخرین آزمون بالادست موفق بود." : "آخرین آزمون بالادست ناموفق بود.") : "";
  $("#dns-health-note").textContent = [failed && "یک یا چند شنونده در دسترس نیست.", note, data.ops?.alert]
    .filter(Boolean).join(" ");
  const list = $("#dns-listeners");
  list.replaceChildren();
  const names = {dns:"حل‌کنندهٔ DNS", gateway:"دروازهٔ HTTPS", game:"مسیر بازی", portal:"صفحهٔ فعال‌سازی", origin:"گیرندهٔ Paqet"};
  for (const listener of listeners) {
    const row = listEntry(list, names[listener.kind], listener.host + ":" + listener.port + " · " + listener.protocol.toUpperCase());
    const badge = document.createElement("span");
    badge.className = "dns-listener-state";
    badge.dataset.ready = String(listener.ready);
    badge.textContent = listener.ready ? "در حال شنود" : "متوقف";
    row.append(badge);
  }
  if (!listeners.length) listEntry(list, "سرویس غیرفعال است.");
  renderDNSCheck(last);
}

function renderGamingDNS(data, updateSettings = false) {
  dnsReport = data;
  const {settings, suggestions, customers} = data;
  const origin = settings.mode === "origin";
  dnsPage.querySelectorAll(".dns-client-only").forEach(element => { element.hidden = origin; });
  dnsNav.querySelector('[data-dns-tab="customers"]').hidden = origin;
  if (!dnsTab) selectDNSTab(settings.enabled ? "overview" : "settings");
  if (origin && dnsTab === "customers") selectDNSTab("overview");
  $("#dns-settings-launch").textContent = settings.enabled ? "تنظیمات سرویس" : "راه‌اندازی سرویس";
  $("#dns-state").textContent = data.demo ? "نسخهٔ نمایشی" : data.online ? (origin ? "گیرندهٔ تونلی فعال است" : "شنوندهٔ DNS فعال است") :
    settings.enabled ? "شنونده در دسترس نیست" : "سرویس غیرفعال است";
  $("#dns-endpoint").textContent = origin ? "شنود خصوصی خارج · 127.0.0.1:" + settings.origin_port :
    settings.address ? "DNS مشتریان " + settings.address : "پس از راه‌اندازی، نشانی اتصال اینجا نمایش داده می‌شود.";
  const count = customers.filter(customer => customer.enabled && !customer.expired).length;
  $("#dns-count").hidden = origin;
  $("#dns-count").textContent = digits.format(count) + " اشتراک فعال";
  if (updateSettings) {
    for (const key of ["bind", "address", "upstream", "activation_domain", "link_port"]) dnsSettings.elements[key].value = settings[key] ?? "";
    dnsSettings.elements.dns_path.value = settings.dns_path || "tunnel";
    dnsSettings.elements.tunnel_domains.value = (settings.tunnel_domains || []).join("\n");
    dnsSettings.elements.secondary.value = settings.secondary || "";
    dnsSettings.elements.custom_https.checked = Boolean(settings.custom_https);
    dnsSettings.elements.watch_sites.value = (settings.watch_sites || []).join("\n");
    dnsSettings.elements.game_rules.value = (settings.game_rules || []).map(r => [r.host, r.port, r.target].filter(Boolean).join(" ")).join("\n");
    dnsSettings.elements.mode.value = settings.mode || "direct";
    dnsSettings.elements.origin_port.value = settings.origin_port || 24553;
    dnsSettings.elements.log_sites.checked = Boolean(settings.log_sites);
    if (data.tunnels) dnsTunnelNames = data.tunnels;
    const tunnel = dnsSettings.elements.tunnel;
    tunnel.replaceChildren(new Option("فوروارد دستی موجود", ""), ...dnsTunnelNames.map(name => new Option(name, name)));
    if (settings.tunnel && !dnsTunnelNames.includes(settings.tunnel)) tunnel.append(new Option(settings.tunnel, settings.tunnel));
    tunnel.value = settings.tunnel || (dnsTunnelNames.length === 1 ? dnsTunnelNames[0] : "");
    const backup = dnsSettings.elements.backup_tunnel;
    backup.replaceChildren(new Option("فوروارد دستی موجود", ""), ...dnsTunnelNames.map(name => new Option(name, name)));
    if (settings.backup?.tunnel && !dnsTunnelNames.includes(settings.backup.tunnel)) backup.append(new Option(settings.backup.tunnel, settings.backup.tunnel));
    backup.value = settings.backup?.tunnel || "";
    dnsSettings.elements.backup_enabled.checked = Boolean(settings.backup);
    dnsSettings.elements.backup_link_port.value = settings.backup?.link_port ?? "";
    $("#dns-backup").open = Boolean(settings.backup);
    $("#dns-backup-status").textContent = settings.backup?.target_port ? `گیرندهٔ ثبت‌شده: 127.0.0.1:${settings.backup.target_port}` : "فایل را از گیرندهٔ دوم بگیرید.";
    $("#dns-peer-status").textContent = settings.target_port ? `گیرندهٔ ثبت‌شده: 127.0.0.1:${settings.target_port}` : "فایل را از گیرندهٔ خارج بگیرید.";
    dnsPeer = undefined;
    dnsBackupPeer = undefined;
    $("#dns-peer-file").value = "";
    $("#dns-backup-file").value = "";
    if (suggestions) {
      $("#dns-addresses").replaceChildren(...suggestions.addresses.map(address => new Option(address)));
      if (!settings.bind) dnsSettings.elements.bind.value = suggestions.bind;
      if (!settings.address) dnsSettings.elements.address.value = suggestions.public;
    }
    dnsSettings.elements.enabled.checked = settings.enabled;
    renderDNSCatalog(data.services, data.groups, settings.services);
    if (pendingDNSGame) chooseGameDNSBundles(pendingDNSGame);
  }
  renderDNSMode();
  renderDNSPerformance(data);
  renderDNSHealth(data);
  renderDNSOps(data, updateSettings);
  renderDNSCustom(data);
  const activationHealth = $("#dns-activation-health");
  activationHealth.hidden = !data.activation;
  if (data.activation) activationHealth.href = data.activation + "/healthz";
  else activationHealth.removeAttribute("href");
  renderDNSCertificate(data.certificate_job);
  showError("#dns-error", data.error);
  $("#dns-activity-card").hidden = !settings.log_sites || origin;
  const activity = $("#dns-activity");
  activity.replaceChildren();
  const treatments = {rewrite:"هدایت DNS", "dns-tunnel":"DNS از تونل", "dns-direct":"DNS مستقیم",
    "tls-tunnel":"اتصال HTTPS از تونل", "tls-direct":"اتصال HTTPS مستقیم"};
  for (const item of data.activity || []) {
    const customer = customers.find(row => row.id === item.customer);
    const result = item.rcode === "NXDOMAIN" ? "دامنه پیدا نشد" : item.ok ? "موفق" : (item.rcode || "ناموفق");
    const line = listEntry(activity, item.host, [treatments[item.route], customer?.label ?? "مشتری حذف‌شده", result,
      item.ms + " ms", new Date(item.time * 1000).toLocaleTimeString("fa-IR")].join(" · "));
    if (!item.ok && !origin) listButton(line, "بررسی مسیر", () => {
      selectDNSTab("domains", {moveFocus:true});
      dnsCustomForm.elements.host.value = item.host;
      dnsCustomForm.elements.host.focus();
      const test = dnsCustomForm.querySelector('[value="diagnose-site"]');
      if (!test.disabled) dnsCustomForm.requestSubmit(test);
    });
  }
  if (!activity.children.length) listEntry(activity, "هنوز فعالیتی ثبت نشده است.");
  renderDNSCustomers(data);
}

function renderDNSCustomers(data) {
  const {customers} = data;
  const rows = $("#dns-customers");
  rows.replaceChildren();
  const query = $("#dns-customer-search").value.toLocaleLowerCase("fa").trim();
  const match = $("#dns-customer-filter").value;
  const now = Date.now() / 1000;
  $("#dns-empty").textContent = customers.length ? "مشتری‌ای با این جست‌وجو پیدا نشد." : "هنوز مشتری ثبت نشده است.";
  $("#dns-delivery-help").hidden = Boolean(data.activation || !customers.length || data.ops?.replica);
  for (const row of customers) {
    const status = !row.enabled ? "تعلیق‌شده" : row.expired ? "منقضی" : "فعال";
    const addresses = [...new Set([...row.addresses, row.activation_ip].filter(Boolean))];
    const expiring = row.enabled && !row.expired && row.expires <= now + 3 * 86400;
    const matchesStatus = !match || ({active:row.enabled && !row.expired, expiring, expired:row.expired, paused:!row.enabled})[match];
    if (!matchesStatus || ![row.label, ...addresses].join(" ").toLocaleLowerCase("fa").includes(query)) continue;
    const line = listEntry(rows, row.label + " · " + status, addresses.join("، ") || "در انتظار ثبت IP");
    const stats = document.createElement("small");
    stats.className = "muted";
    stats.textContent = (data.plans?.[row.plan]?.[0] || "سفارشی") + " · اعتبار تا " + new Date(row.expires * 1000).toLocaleDateString("fa-IR") +
      " · " + digits.format(row.queries) + " پاسخ از زمان راه‌اندازی";
    line.append(stats);
    listButton(line, "ویرایش یا تمدید", async () => openDNSCustomer(row));
    listButton(line, row.enabled ? "تعلیق" : "فعال‌سازی", async () => changeDNSCustomer("toggle", row));
    if (data.activation) listButton(line, "ابطال لینک ثبت و DoH", async () => {
      if (await confirmAction("لینک‌های تحویل‌شده به این مشتری باطل شوند؟", {ok:"ابطال", danger:true})) await changeDNSCustomer("revoke", row);
    });
    if (data.activation && !data.ops?.replica && row.enabled && !row.expired) {
      listButton(line, "کپی لینک فعال‌سازی", async () => copyDNSActivation(row));
    }
    listButton(line, "حذف", async () => {
      if (await confirmAction("دسترسی این مشتری حذف شود؟", {ok:"حذف", danger:true})) await changeDNSCustomer("delete", row);
    });
  }
  $("#dns-empty").hidden = rows.children.length > 0;
}
$("#dns-customer-search").oninput = $("#dns-customer-filter").onchange = () => {
  if (dnsReport) renderDNSCustomers(dnsReport);
};

async function loadGamingDNS(updateSettings = true) {
  if (dnsRefreshing && !updateSettings) return;
  dnsRefreshing = true;
  try {
    renderGamingDNS(await api("gaming-dns"), updateSettings);
  } catch (error) {
    showError("#dns-error", error.message);
  } finally { dnsRefreshing = false; }
}
$("#dns-activity-refresh").onclick = () => loadGamingDNS(false);
$("#dns-performance-refresh").onclick = () => loadGamingDNS(false);
$("#dns-cache-clear").onclick = async () => {
  const button = $("#dns-cache-clear");
  button.disabled = true;
  try {
    renderGamingDNS(await api("gaming-dns", {action:"clear-cache"}));
    toast("کش DNS پاک شد.");
  } catch (error) { showError("#dns-error", error.message); }
  finally { button.disabled = false; }
};

$("#dns-peer-file").onchange = async event => {
  const field = event.target;
  const file = field.files[0];
  dnsPeer = undefined;
  showError("#dns-error");
  try {
    const profile = await jsonFile(field);
    if (!profile || field.files[0] !== file) return;
    if (profile.format !== "paqet-gaming-dns-v1" || !Array.isArray(profile.services) || !/^[a-f0-9]{64}$/.test(profile.key)) {
      throw new Error("فایل اتصال DNS گیرندهٔ خارج معتبر نیست.");
    }
    dnsPeer = profile;
    $("#dns-peer-status").textContent = `گیرندهٔ فایل: 127.0.0.1:${profile.port}`;
    $("#dns-presets").querySelectorAll("input").forEach(input => { input.checked = profile.services.includes(input.value); });
    filterDNSCatalog();
  } catch (error) { showError("#dns-error", error.message); }
};

$("#dns-backup-file").onchange = async event => {
  const field = event.target;
  const file = field.files[0];
  dnsBackupPeer = undefined;
  showError("#dns-error");
  try {
    const profile = await jsonFile(field);
    if (!profile || field.files[0] !== file) return;
    if (profile.format !== "paqet-gaming-dns-v1" || !Array.isArray(profile.services) || !/^[a-f0-9]{64}$/.test(profile.key)) {
      throw new Error("فایل اتصال پشتیبان معتبر نیست.");
    }
    dnsBackupPeer = profile;
    $("#dns-backup-status").textContent = `گیرندهٔ فایل: 127.0.0.1:${profile.port}`;
  } catch (error) { showError("#dns-error", error.message); }
};

$("#dns-export").onclick = async () => {
  try { downloadJson("paqet-gaming-dns-peer.json", await api("gaming-dns", {action:"profile"})); }
  catch (error) { showError("#dns-error", error.message); }
};

$("#dns-certificate").onclick = async () => {
  try {
    renderDNSCertificate(await api("gaming-dns", {action:"certificate", domain:dnsSettings.elements.activation_domain.value.trim()}));
  } catch (error) { showError("#dns-error", error.message); }
};
$("#dns-activation-check").onclick = async () => {
  const button = $("#dns-activation-check");
  const selector = "#dns-activation-result";
  button.disabled = true;
  showError(selector, "در حال بررسی رکوردهای عمومی و HTTPS ثبت IP…");
  try {
    const fields = dnsSettings.elements;
    const report = await api("gaming-dns", {action:"activation-check", domain:fields.activation_domain.value.trim(), address:fields.address.value.trim()});
    const lines = ["رکورد A عمومی " + (report.ipv4.join("، ") || "—"),
      "گواهی " + ({ready:"معتبر", expired:"منقضی", invalid:"نامعتبر", missing:"پیدا نشد"}[report.certificate] || "نامشخص"),
      "شنوندهٔ محلی HTTPS " + ({ready:"پاسخ داد", inactive:"هنوز فعال نشده", verify:"زنجیره یا نام گواهی تأیید نشد",
        connect:"اتصال محلی ناموفق", http:"مسیر سلامت پاسخ معتبر نداد"}[report.listener] || "نامشخص")];
    if (!report.dns_ok) lines.push("پاسخ DNS عمومی قابل بررسی نبود.");
    else if (report.expected && (report.ipv4.length !== 1 || report.ipv4[0] !== report.expected)) {
      lines.push("رکورد A این زیردامنه باید مستقیم به " + report.expected + " برسد. در آروان وضعیت غیرابری را بررسی کنید.");
    }
    if (report.ipv6.length) lines.push("رکورد AAAA دیده شد. این سرویس ثبت IP روی IPv4 گوش می‌دهد.");
    if (report.listener === "ready") lines.push("برای بررسی فایروال و مسیر عمومی، صفحهٔ سلامت را از اینترنت مشتری باز کنید.");
    showError(selector, lines.join("\n"));
  } catch (error) { showError(selector, error.message); }
  finally { button.disabled = false; }
};

$("#dns-lookup").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const selector = "#dns-lookup-result";
  button.disabled = true;
  showError(selector, "در حال بررسی پاسخ دامنه…");
  try {
    const report = await api("gaming-dns", {action:"inspect-dns", host:form.elements.host.value.trim(), kind:form.elements.kind.value});
    const route = {rewrite:"هدایت به ورودی", "dns-tunnel":"گیرندهٔ خارج", "dns-direct":"بالادست همین میزبان"}[report.route];
    const records = report.addresses.join("، ") || (report.rcode === "NOERROR" ? "برای این نوع رکورد آدرسی برنگشت." : "");
    showError(selector, [report.host + " · " + route, report.rcode === "DEMO" ? "حالت نمایشی" :
      report.rcode + " · " + digits.format(report.ms) + " میلی‌ثانیه", records].filter(Boolean).join("\n"));
  } catch (error) { showError(selector, error.message); }
  finally { button.disabled = false; }
};

$("#dns-site-form").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const selector = "#dns-site-result";
  button.disabled = true;
  showError(selector, "در حال بررسی مقصد از مسیر فعال…");
  try {
    const report = await api("gaming-dns", {action:"test-site", host:form.elements.host.value.trim()});
    const detail = report.status ? "TLS معتبر · پاسخ HTTP " + report.status : ({upstream:"اتصال به مقصد یا مسیر تونل برقرار نشد.",
      tls:"مذاکرهٔ TLS با مقصد کامل نشد.", certificate:"گواهی TLS مقصد برای این دامنه تأیید نشد.",
      http:"TLS برقرار شد ولی پاسخ HTTP معتبر دریافت نشد."}[report.stage]);
    const route = report.route === "tunnel" ? (dnsRouteNames[report.egress] || "مسیر Paqet") : "مسیر مستقیم";
    showError(selector, (report.demo ? "نمونهٔ نمایشی · " : "") + report.host + " · " + route + "\n" + detail + " · " + report.ms + " ms");
  } catch (error) { showError(selector, error.message); }
  finally { button.disabled = false; }
};
setInterval(() => {
  if (currentPage === "gaming-dns" && $("#dns-certificate").disabled && !document.hidden) loadGamingDNS(false);
}, 3000);
setInterval(() => {
  if (currentPage === "gaming-dns" && !document.hidden && ["overview", "diagnostics"].includes(dnsTab) &&
      !$("#dns-certificate").disabled && !dnsChecking && !document.activeElement?.closest("#dns-activity, #dns-route-stats, #ops-evidence")) loadGamingDNS(false);
}, 12000);

dnsSettings.onsubmit = async event => {
  event.preventDefault();
  const button = dnsSettings.querySelector("[type=submit]");
  const fields = new FormData(dnsSettings);
  const backup = fields.has("backup_enabled") ? {tunnel:fields.get("backup_tunnel"),
    link_port:fields.get("backup_link_port"), profile:dnsBackupPeer} : null;
  button.disabled = true;
  showError("#dns-settings-error");
  try {
    const report = await api("gaming-dns", {action:"settings", bind:fields.get("bind").trim(), mode:fields.get("mode"),
      address:fields.get("address").trim(), upstream:fields.get("upstream"),
      dns_path:fields.get("dns_path"), tunnel_domains:fields.get("tunnel_domains").trim().split(/\s+/).filter(Boolean),
      custom_https:fields.has("custom_https"), watch_sites:fields.get("watch_sites").trim().split(/\s+/).filter(Boolean),
      secondary:fields.get("secondary").trim(), game_rules:fields.get("mode") === "direct" ? [] : fields.get("game_rules").trim().split(/\n/).filter(Boolean).map(line => {
        const [host, port, target, ...extra] = line.trim().split(/\s+/);
        if (extra.length) throw Error("هر مسیر UDP باید در یک سطر جدا باشد.");
        return {host, port, target};
      }), services:fields.getAll("services"), enabled:fields.has("enabled"), origin_port:fields.get("origin_port"),
      link_port:fields.get("link_port"), tunnel:fields.get("tunnel"), profile:dnsPeer, backup,
      activation_domain:fields.get("activation_domain").trim(), log_sites:fields.has("log_sites")});
    renderGamingDNS(report, true);
    if (report.settings.enabled && (report.online || report.demo)) selectDNSTab("overview", {moveFocus:true});
    toast("تنظیمات DNS اعمال شد.");
  } catch (error) { showError("#dns-settings-error", error.message); }
  finally { button.disabled = false; }
};

$("#dns-support").onclick = async event => {
  const button = event.currentTarget;
  button.disabled = true;
  showError("#dns-support-status", "در حال آزمون گیرنده‌ها و بررسی لاگ تونل‌ها…");
  try {
    const report = await api("gaming-dns", {action:"support-report"});
    downloadJson("paqet-support-" + (report.settings.mode || "direct") + "-" + Date.now() + ".json", report);
    showError("#dns-support-status", "گزارش آماده شد. فایل شامل نشانی‌های شبکه و نام تونل‌هاست.");
  } catch (error) { showError("#dns-support-status", error.message); }
  finally { button.disabled = false; }
};

$("#dns-check").onclick = async () => {
  const button = $("#dns-check");
  button.disabled = true;
  dnsChecking = true;
  $("#dns-check-empty").hidden = true;
  showError("#dns-check-result", "در حال بررسی رابط‌ها و پاسخ بالادست…");
  try {
    const report = await api("gaming-dns", {action:"check"});
    $("#dns-addresses").replaceChildren(...report.addresses.map(address => new Option(address)));
    dnsChecking = false;
    renderDNSCheck(report);
    await loadGamingDNS(false);
  } catch (error) { showError("#dns-check-result", error.message); }
  finally {
    button.disabled = false;
    dnsChecking = false;
  }
};

function openDNSCustomer(row) {
  dnsCustomerID = row?.id;
  dnsCustomerForm.reset();
  const plan = dnsCustomerForm.elements.plan;
  plan.replaceChildren(...Object.entries(dnsReport?.plans || {}).map(([key, info]) => new Option(info[0], key)));
  plan.value = row?.plan || (row ? "custom" : "monthly");
  dnsCustomerForm.elements.addresses.required = !dnsReport?.activation;
  if (row) {
    dnsCustomerForm.elements.label.value = row.label;
    dnsCustomerForm.elements.addresses.value = row.addresses.join("\n");
    dnsCustomerForm.elements.days.value = "";
  }
  showError("#dns-customer-error");
  $("#dns-customer-dialog").showModal();
}
dnsCustomerForm.elements.plan.onchange = () => {
  dnsCustomerForm.elements.days.value = dnsReport.plans[dnsCustomerForm.elements.plan.value]?.[1] ?? "";
};
$("#dns-add").onclick = () => openDNSCustomer();
dnsCustomerForm.onsubmit = async event => {
  event.preventDefault();
  const button = dnsCustomerForm.querySelector("[type=submit]");
  const {label, addresses, days, plan} = Object.fromEntries(new FormData(dnsCustomerForm));
  button.disabled = true;
  showError("#dns-customer-error");
  try {
    renderGamingDNS(await api("gaming-dns", {action:"save", id:dnsCustomerID, label, days, plan,
      addresses:addresses.trim().split(/[\s,،]+/).filter(Boolean)}));
    $("#dns-customer-dialog").close();
    toast("دسترسی مشتری ذخیره شد.");
  } catch (error) { showError("#dns-customer-error", error.message); }
  finally { button.disabled = false; }
};

async function changeDNSCustomer(action, customer) {
  try { renderGamingDNS(await api("gaming-dns", {action, id:customer.id})); }
  catch (error) { showError("#dns-error", error.message); }
}

const activationLinkDialog = $("#dns-link-dialog");
const activationLinkField = $("#dns-link-value");
activationLinkDialog.addEventListener("close", () => { activationLinkField.value = ""; });

async function copyDNSActivation(customer) {
  showError("#dns-error");
  try {
    const {url} = await api("gaming-dns", {action:"activation-link", id:customer.id});
    try {
      await navigator.clipboard.writeText(url);
      toast("لینک فعال‌سازی کپی شد.");
      return;
    } catch {
      // The panel may be served over plain HTTP, where the clipboard API is unavailable.
    }
    activationLinkField.value = url;
    activationLinkDialog.showModal();
    activationLinkField.select();
    if (document.execCommand("copy")) {
      activationLinkDialog.close();
      toast("لینک فعال‌سازی کپی شد.");
    }
  } catch (error) {
    showError("#dns-error", error.message);
  }
}

const dnsCustomForm = $("#dns-custom-form");

function siteReport(report) {
  function probe(value) {
    if (!value) return "—";
    const states = {upstream:"DNS یا اتصال مقصد برقرار نشد", tls:"اتصال TLS کامل نشد", certificate:"گواهی معتبر نبود", http:"پاسخ HTTP دریافت نشد"};
    return (value.status ? "HTTP " + value.status : states[value.stage]) + " · " + value.ms + " ms";
  }
  const action = report.applied ? "قاعده خودکار منتشر شد." : report.routed ? "عبور از دروازه فعال است." :
    report.suggested ? "مسیر Paqet موفق بود. می‌توانید این دامنه را به مسیر سفارشی اضافه کنید." : "";
  return [report.host, "مستقیم: " + probe(report.direct), "Paqet: " + probe(report.tunnel), action,
    report.udp_ports.length ? "پورت UDP تنظیم‌شده: " + report.udp_ports.join("، ") : ""].filter(Boolean).join(" · ");
}

function renderDNSCustom(data) {
  const {settings, ops} = data;
  dnsCustomForm.querySelector('[value="site-save"]').disabled = !settings.custom_https || Boolean(ops?.replica);
  const items = $("#dns-custom-list");
  items.replaceChildren();
  for (const [pkg, route, match, host] of ops?.policy || []) {
    if (pkg !== "custom") continue;
    const row = listEntry(items, host, (match === "suffix" ? "دامنه و زیردامنه‌ها" : "فقط همین نام") +
      " · " + (route === "route" ? "دروازهٔ HTTPS" : "DNS عادی"));
    if (!settings.custom_https || ops.replica) continue;
    listButton(row, "ویرایش", () => {
      dnsCustomForm.elements.host.value = host;
      dnsCustomForm.elements.route.value = route;
      dnsCustomForm.elements.match.value = match;
      dnsCustomForm.elements.host.focus();
    });
    listButton(row, "حذف", async () => {
      if (!await confirmAction("قاعدهٔ این دامنه حذف شود؟", {ok:"حذف", danger:true})) return;
      try { renderGamingDNS(await api("gaming-dns", {action:"site-remove", host, match})); }
      catch (error) { showError("#dns-custom-result", error.message); }
    });
  }
  for (const report of data.site_checks || []) listEntry(items, "آخرین آزمون", siteReport(report));
}

dnsCustomForm.onsubmit = async event => {
  event.preventDefault();
  const button = event.submitter;
  if (!button) return;
  const {host, match, route} = dnsCustomForm.elements;
  button.disabled = true;
  showError("#dns-custom-result");
  try {
    const report = await api("gaming-dns", {action:button.value, host:host.value.trim(), match:match.value, route:route.value});
    if (button.value === "diagnose-site") showError("#dns-custom-result", siteReport(report));
    else {
      renderGamingDNS(report);
      showError("#dns-custom-result", "قاعده ذخیره شد.");
    }
  } catch (error) { showError("#dns-custom-result", error.message); }
  finally { button.disabled = false; }
};

const dnsOpLabels = {"policy-website":"قاعدهٔ سایت سفارشی", "policy-auto-website":"اصلاح خودکار مسیر سایت",packages:"تغییر بسته‌های فعال", save:"ثبت یا تمدید", toggle:"تغییر وضعیت", delete:"حذف مشترک", revoke:"ابطال لینک",
  "policy-save":"انتشار قواعد", "policy-rollback":"بازگردانی قواعد", "node-key":"صدور کلید نود",
  "node-pair":"اتصال نود", "node-stop":"توقف همگام‌سازی", sync:"همگام‌سازی", restore:"بازیابی اطلاعات", enroll:"ثبت IP"};
function renderDNSOps(data, reset) {
  const ops = data.ops;
  if (!ops) return;
  const since = ops.sync ? new Date(ops.sync * 1000).toLocaleTimeString("fa-IR") : "در انتظار دریافت";
  $("#dns-ops-status").textContent = [ops.alert, "نسخهٔ قواعد " + digits.format(ops.revision),
    ops.replica && (ops.replica + " · آخرین همگام‌سازی " + since),
    "نشست‌های UDP " + digits.format(ops.udp.sessions || 0),
    "ارسال / دریافت (بایت) " + (ops.udp.sent_bytes || 0) + " / " + (ops.udp.received_bytes || 0),
    ops.udp.failed && ("اتصال ناموفق UDP " + ops.udp.failed),
    ops.udp.queue_drops && ("دیتاگرام حذف‌شده در صف " + ops.udp.queue_drops),
    ops.udp.stale_drops && ("دیتاگرام منقضی در صف " + ops.udp.stale_drops)].filter(Boolean).join(" · ");
  if (reset) {
    $("#ops-rules").value = ops.policy.map(row => row.join(" ")).join("\n");
    $("#ops-rules").dataset.revision = ops.revision;
    $("#ops-package").replaceChildren(...data.services.map(row => new Option(row.label, row.id)));
    $("#ops-packages").textContent = "شناسهٔ بسته‌ها · " + data.services.map(row => row.id).join("، ");
  }
  $('[data-op="policy-rollback"]').disabled = !ops.rollback;
  const evidence = $("#ops-evidence"), audit = $("#ops-audit");
  evidence.replaceChildren();
  audit.replaceChildren();
  const stages = {login:"ورود", shop:"فروشگاه", download:"دانلود", match:"مسابقه", voice:"صدا"};
  for (const item of [...ops.acceptance].reverse()) {
    listEntry(evidence, [item.service, stages[item.stage], item.ok ? "موفق" : "ناموفق"].join(" · "),
      [item.device, item.network, new Date(item.time * 1000).toLocaleString("fa-IR")].join(" · "));
  }
  for (const item of [...ops.audit].reverse()) listEntry(audit, dnsOpLabels[item.action] || item.action,
    new Date(item.time * 1000).toLocaleString("fa-IR") + " · " + item.detail);
  if (!audit.children.length) listEntry(audit, "هنوز رویدادی ثبت نشده است.");
  if (!evidence.children.length) listEntry(evidence, "هنوز نتیجهٔ آزمون دستگاه ثبت نشده است.");
}

dnsPage.addEventListener("click", async event => {
  const button = event.target.closest("[data-op]");
  if (!button) return;
  const action = button.dataset.op, payload = {action};
  const confirmations = {"node-pair":"مشترکان و قواعد این ورودی با نسخهٔ اصلی جایگزین شوند؟",
    restore:"مشترکان و قواعد فعلی با نسخهٔ فایل جایگزین شوند؟", "node-key":"کلید اتصال قبلی باطل و کلید تازه صادر شود؟",
    "node-stop":"این نود مستقل شود و دریافت تغییرات مشترکان متوقف شود؟", "policy-rollback":"نسخهٔ قبلی قواعد فعال شود؟"};
  if (confirmations[action] && !await confirmAction(confirmations[action], {ok:"تأیید"})) return;
  const result = $("#dns-action-" + button.closest("[data-dns-view]").dataset.dnsView);
  result.hidden = false;
  result.textContent = "در حال انجام…";
  button.disabled = true;
  try {
    if (action.startsWith("policy-")) Object.assign(payload, {rules:$("#ops-rules").value, revision:Number($("#ops-rules").dataset.revision)});
    if (action === "evidence") Object.assign(payload, {service:$("#ops-package").value, stage:$("#ops-stage").value,
      ok:$("#ops-ok").value === "yes", device:$("#ops-device").value, network:$("#ops-network").value});
    if (["backup", "verify", "restore"].includes(action)) payload.password = $("#ops-password").value;
    if (["verify", "restore", "node-pair"].includes(action)) {
      const file = $(action === "node-pair" ? "#ops-peer" : "#ops-box").files[0];
      if (!file || file.size > 500000) throw Error("یک فایل JSON معتبر را انتخاب کنید.");
      const box = JSON.parse(await file.text());
      if (action === "node-pair") Object.assign(payload, {domain:box.domain, token:box.token});
      else payload.box = box;
    }
    const response = await api("gaming-dns", payload);
    result.textContent = "انجام شد.";
    if (action === "backup" || action === "node-key") downloadJson("gaming-dns-" + action + ".json", response);
    else if (action === "verify") result.textContent = "آزمون بازیابی موفق · " + response.customers + " مشترک · " + response.rules + " قاعده";
    else if (action === "policy-preview") result.textContent = ["افزوده", ...response.added.map(r => r.join(" ")),
      "حذف", ...response.removed.map(r => r.join(" "))].join(" · ");
    else renderGamingDNS(response, true);
    if (payload.password) $("#ops-password").value = "";
  } catch (error) { result.textContent = error.message; }
  finally { button.disabled = action === "policy-rollback" && !dnsReport.ops.rollback; }
});

const gamePlatformNames = {P:"رایانه", C:"کنسول", M:"موبایل"};
const gameLibraryPageSize = 24;
let gameLibraryLimit = gameLibraryPageSize;
let gameLibrary;
let gameLibraryLoading = false;
let pendingDNSGame;

function normalizeGameSearch(value) {
  return value.normalize("NFKC").toLowerCase().replace(/ك/g, "ک").replace(/ي|ى/g, "ی")
    .replace(/[‌ـ]/g, " ").replace(/[ً-ٟ]/g, "").trim();
}

async function loadGameLibrary() {
  if (gameLibrary || gameLibraryLoading) return;
  gameLibraryLoading = true;
  try {
    gameLibrary = await api("game-catalog");
    const groups = Object.entries(gameLibrary.groups);
    $("#game-library-group").append(...groups.map(([id, name]) => new Option(name, id)));
    vpnClientForm.elements.game.append(...groups.map(([id, name]) => {
      const group = document.createElement("optgroup");
      group.label = name;
      for (const game of gameLibrary.titles.filter(game => game.group === id)) group.append(new Option(game.title, game.id));
      return group;
    }));
    renderGameLibrary();
  } catch (error) {
    $("#game-library-count").textContent = error.message;
  } finally { gameLibraryLoading = false; }
}

function renderGameLibrary() {
  if (!gameLibrary) return;
  const query = normalizeGameSearch($("#game-library-search").value).split(/\s+/).filter(Boolean);
  const group = $("#game-library-group").value, platform = $("#game-library-platform").value;
  const matches = gameLibrary.titles.filter(game => {
    const index = normalizeGameSearch([game.title, game.id, game.aliases].join(" "));
    return (!group || game.group === group) && (!platform || game.platforms.includes(platform)) &&
      query.every(word => index.includes(word));
  });
  const grid = $("#game-library-grid");
  grid.replaceChildren();
  $("#game-library-count").textContent = matches.length ? digits.format(matches.length) + " عنوان از " +
    digits.format(gameLibrary.titles.length) + " مورد" : "بازی‌ای با این جست‌وجو پیدا نشد.";
  $("#game-library-more").hidden = matches.length <= gameLibraryLimit;
  for (const game of matches.slice(0, gameLibraryLimit)) {
    const card = document.createElement("article");
    card.className = "game-title-card";
    const title = document.createElement("h3");
    title.textContent = game.title;
    title.dir = "auto";
    const type = document.createElement("p");
    type.className = "muted";
    type.textContent = gameLibrary.groups[game.group] + " · " + game.platforms.map(code => gamePlatformNames[code]).join("، ");
    const details = document.createElement("details");
    const caption = document.createElement("summary");
    caption.textContent = "بسته‌ها و دامنه‌های DNS";
    const bundles = document.createElement("ul");
    for (const key of game.bundles) {
      const info = gameLibrary.bundles[key];
      const row = listEntry(bundles, info.name, info.domains.join("، "));
      if (info.support) {
        const link = document.createElement("a");
        link.href = info.support;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "راهنمای ناشر";
        row.append(link);
      }
    }
    details.append(caption, bundles);
    const actions = document.createElement("div");
    actions.className = "inventory-actions";
    listButton(actions, "ساخت پروفایل", () => openGameProfile(game));
    listButton(actions, "انتخاب بسته‌های DNS", () => {
      pendingDNSGame = game;
      selectPage("gaming-dns");
    });
    card.append(title, type, details, actions);
    grid.append(card);
  }
}

function chooseGameDNSBundles(game) {
  pendingDNSGame = undefined;
  selectDNSTab("settings", {moveFocus:true});
  $("#dns-presets").closest("details").open = true;
  $("#dns-catalog-search").value = game.id;
  $("#dns-catalog-selected").checked = false;
  $('[data-dns-catalog="games"]').click();
  for (const option of $("#dns-presets").querySelectorAll('input[name="services"]')) {
    if (game.bundles.includes(option.value)) option.checked = true;
  }
  filterDNSCatalog();
  $("#dns-catalog-search").focus();
  toast("بسته‌ها برای " + game.title + " انتخاب شدند. برای اعمال، تنظیمات را ذخیره کن.");
}

function openGameProfile(game) {
  selectPanelView($("#game-vpn"), "clients");
  $("#vpn-client-editor").open = true;
  vpnClientForm.elements.game.value = game?.id || "";
  vpnClientForm.elements.routing.value = "auto";
  vpnClientForm.elements.label.value = "";
  vpnClientForm.elements.label.required = !game;
  vpnClientForm.elements.label.placeholder = game?.title || "رایانهٔ بازی";
  syncVPNRouting();
  vpnClientForm.elements.game.focus();
}

for (const id of ["game-library-search", "game-library-group", "game-library-platform"]) {
  document.getElementById(id).addEventListener(id.endsWith("search") ? "input" : "change", () => {
    gameLibraryLimit = gameLibraryPageSize;
    renderGameLibrary();
  });
}
$("#game-library-more").onclick = () => {
  const prior = gameLibraryLimit;
  gameLibraryLimit += gameLibraryPageSize;
  renderGameLibrary();
  $("#game-library-grid").children[prior]?.querySelector("summary").focus();
};
$("#game-library-custom").onclick = () => openGameProfile();

const vpnGatewayForm = $("#vpn-gateway-form");
const vpnIngressForm = $("#vpn-ingress-form");
const vpnClientForm = $("#vpn-client-form");
const vpnProtocol = {wireguard:"WireGuard", openvpn:"OpenVPN"};
let vpnData;
let vpnEntryFile;

function syncVPNRouting() {
  const form = vpnClientForm.elements;
  const sdr = form.routing.querySelector('[value="sdr"]');
  sdr.hidden = sdr.disabled = form.game.value !== "cs2";
  if (sdr.disabled && form.routing.value === "sdr") form.routing.value = "auto";
  $("#vpn-sdr-note").hidden = form.routing.value !== "sdr";
  const split = form.routing.value === "split";
  form.routes.disabled = !split;
  form.routes.required = split;
  $("#vpn-client-routes").hidden = !split;
}
vpnClientForm.elements.routing.onchange = syncVPNRouting;
vpnClientForm.elements.game.onchange = event => {
  const game = gameLibrary?.titles.find(game => game.id === event.target.value);
  vpnClientForm.elements.label.placeholder = game?.title || "رایانهٔ بازی";
  vpnClientForm.elements.label.required = !game;
  syncVPNRouting();
};


function vpnOptions(field, items, placeholder, initial) {
  const previous = field.value || initial;
  field.replaceChildren(new Option(placeholder, ""), ...items.map(([id, label]) => new Option(label, id)));
  if (items.some(([id]) => id === previous)) field.value = previous;
  else if (items.length === 1) field.value = items[0][0];
}

function renderGameVPN(data) {
  vpnData = data;
  const {gateway, ingress, tunnels, clients} = data;
  vpnOptions(vpnGatewayForm.elements.tunnel, tunnels.server.map(row => [row.name, row.name + " · " + row.endpoint]), "تونل سرور فعال", gateway.tunnel);
  vpnOptions(vpnIngressForm.elements.tunnel, tunnels.client.map(row => [row.name, row.name + " · " + row.endpoint]), "تونل کلاینت فعال", ingress.tunnel);
  const endpoint = vpnIngressForm.elements.address;
  if (!endpoint.value && ingress.address) endpoint.value = ingress.address;
  if (gateway.address && !vpnGatewayForm.elements.address.value) vpnGatewayForm.elements.address.value = gateway.address;
  if (!vpnGatewayForm.dataset.loaded && gateway.protocols?.length) {
    for (const option of vpnGatewayForm.elements.protocols) option.checked = gateway.protocols.includes(option.value);
  }
  vpnGatewayForm.dataset.loaded = "1";
  for (const [kind, port] of Object.entries(ingress.ports || {})) {
    if (!vpnIngressForm.elements[kind].dataset.edited) vpnIngressForm.elements[kind].value = port;
  }
  $("#vpn-pairing-file").hidden = $("#vpn-stop-gateway").hidden = !gateway.protocols?.length;
  $("#vpn-ingress-file").hidden = !ingress.address;
  $("#vpn-disconnect").hidden = !ingress.address;
  const status = $("#vpn-status-list");
  status.replaceChildren();
  listEntry(status, "ورودی Paqet", ingress.address ? ingress.address + " · " + (ingress.active ? "فوروارد ثبت و تونل فعال است" : "فوروارد یا تونل نیاز به بررسی دارد") : "ورودی تنظیم نشده است");
  for (const kind of Object.keys(vpnProtocol)) {
    const running = gateway.services[kind];
    const state = running === undefined ? "راه‌اندازی نشده" : running ? (data.demo ? "فعال در نسخهٔ نمایشی" : "فعال") : "متوقف";
    listEntry(status, vpnProtocol[kind] + " · " + state, "نشانی آزمون پس از اتصال " + data.test[kind]);
  }

  vpnOptions(vpnClientForm.elements.protocol, (gateway.protocols || []).map(kind => [kind, vpnProtocol[kind]]),
    "پروتکل فعال روی گیرنده");
  fillVPNClientEndpoint();
  const clientList = $("#vpn-client-list");
  clientList.replaceChildren();
  for (const client of clients) {
    const state = client.protocol === "wireguard" ?
      (client.handshake ? "آخرین دست‌دهی " + new Date(client.handshake * 1000).toLocaleString("fa-IR") : "در انتظار دست‌دهی") :
      (client.online ? "متصل" : "قطع");
    const title = [client.label, client.game && client.game !== client.label && client.game, vpnProtocol[client.protocol]];
    const line = listEntry(clientList, title.filter(Boolean).join(" · "), client.ip + " · " + state);
    listButton(line, "ابطال", async () => {
      if (!await confirmAction(client.protocol === "openvpn" ?
        "پروفایل باطل شود؟ سرویس OpenVPN یک بار راه‌اندازی مجدد می‌شود." : "پروفایل باطل شود؟",
      {ok:"ابطال", danger:true})) return;
      await runVPNAction({action:"revoke", id:client.id}, "پروفایل باطل شد.");
    });
  }
  if (!clients.length) listEntry(clientList, "هنوز پروفایلی ساخته نشده است.");
}

async function loadGameVPN() {
  const button = $("#vpn-refresh");
  button.disabled = true;
  try { renderGameVPN(await api("game-vpn")); }
  catch (error) { showError("#vpn-result", error.message); }
  finally { button.disabled = false; }
}
$("#vpn-refresh").onclick = () => {
  loadGameVPN();
  loadGameLibrary();
};

function fillVPNClientEndpoint(force = false) {
  const {protocol, address, port} = vpnClientForm.elements;
  const entry = vpnEntryFile || vpnData?.ingress;
  if (entry?.address && (force || !address.value)) address.value = entry.address;
  if (force || !port.value) port.value = entry?.ports?.[protocol.value] || vpnData?.defaults?.[protocol.value] || "";
}
vpnClientForm.elements.protocol.onchange = () => fillVPNClientEndpoint(true);
for (const kind of Object.keys(vpnProtocol)) {
  vpnIngressForm.elements[kind].oninput = event => { event.target.dataset.edited = "1"; };
}
$("#vpn-client-entry").onchange = async event => {
  try {
    const file = await jsonFile(event.target);
    if (!file || file.format !== "paqet-game-entry-v1") throw Error("فایل نشانی ورودی معتبر نیست.");
    vpnEntryFile = file;
    fillVPNClientEndpoint(true);
    showError("#vpn-result");
  } catch (error) { showError("#vpn-result", error.message); }
};

async function runVPNAction(data, message) {
  showError("#vpn-result", "در حال انجام…");
  try {
    const result = await api("game-vpn", data);
    if (data.action === "client") {
      const link = document.createElement("a");
      link.download = result.name;
      link.href = URL.createObjectURL(new Blob([result.config], {type:"text/plain"}));
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      $("#vpn-client-editor").open = false;
      vpnClientForm.elements.label.value = "";
      await loadGameVPN();
    } else if (data.action === "pairing-file") downloadJson("paqet-game-gateway.json", result);
    else renderGameVPN(result);
    showError("#vpn-result", message);
    return true;
  } catch (error) { showError("#vpn-result", error.message); return false; }
}

for (const [form, action, message] of [
  [vpnGatewayForm, "gateway", "گیرنده آماده است. فایل جفت‌سازی را برای پنل ایران بگیر."],
  [vpnIngressForm, "ingress", "فوروارد UDP ثبت شد. فایل نشانی را در پنل خارج برای ساخت پروفایل وارد کن."],
  [vpnClientForm, "client", "پروفایل ساخته شد. فایل را برای همین دستگاه نگه دار."],
]) {
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector("[type=submit]");
    button.disabled = true;
    try {
      const fields = new FormData(form);
      const data = Object.fromEntries(fields);
      if (action === "gateway") data.protocols = fields.getAll("protocols");
      if (action === "ingress") data.profile = await jsonFile($("#vpn-pairing-input"));
      await runVPNAction({...data, action}, message);
    } catch (error) { showError("#vpn-result", error.message); }
    finally { button.disabled = false; }
  };
}
$("#vpn-pairing-file").onclick = () => runVPNAction({action:"pairing-file"}, "فایل جفت‌سازی آماده شد.");
$("#vpn-ingress-file").onclick = () => {
  const {address, ports} = vpnData.ingress;
  downloadJson("paqet-game-ingress.json", {format:"paqet-game-entry-v1", address, ports});
};
$("#vpn-disconnect").onclick = async () => {
  if (await confirmAction("فورواردهایی که پنل برای VPN روی این تونل ساخته حذف شوند؟", {ok:"جدا کردن", danger:true})) {
    await runVPNAction({action:"disconnect"}, "ورودی جدا شد.");
  }
};

$("#vpn-stop-gateway").onclick = async () => {
  if (await confirmAction("سرویس‌های VPN خارج متوقف شوند؟ پروفایل‌ها برای فعال‌سازی بعدی ذخیره می‌مانند.", {ok:"توقف", danger:true})) {
    await runVPNAction({action:"gateway-stop"}, "گیرنده متوقف شد.");
  }
};
