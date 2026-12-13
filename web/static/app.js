import { loadPair, pairOptions, loadBackups } from "./paired.js";
import { paintWatch } from "./path-watch.js";
import {loadResume} from "./continuity.js";
import { configureComparison } from "./comparison.js";
import { configureWorkspace, matchingTunnels, paintAccess } from "./workspace.js";
import { $, api, cell, confirmAction, digits, downloadJson, icon, iconElement, jsonFile, labelButton, listButton, listEntry, reportList, selectPanelView, setMenu, showError, showLogin, toast } from "./ui.js";
import { configureRelays, loadRelays, openRelay, quicAvailable, routeNames, updateTransportAvailability } from "./relays.js";
import { configureGamingDNS, findGame, loadGameLibrary, loadGamingDNS } from "./gaming-dns.js";
import { configureGameVPN, loadGameVPN } from "./game-vpn.js";
import { configureUpdates, loadUpdates } from "./updates.js";
import { loadServiceChecks } from "./service-checks.js";
import { clearXrayProfiles, loadXrayService } from "./xray.js";

const states = {active:"فعال", inactive:"متوقف", failed:"ناموفق", activating:"در حال شروع",
  deactivating:"در حال توقف", reloading:"در حال بارگذاری", unregistered:"بدون سرویس"};
const roles = {server:"سرور", client:"کلاینت"};
const pages = {resume:"تداوم اتصال","game-vpn":"VPN بازی", overview:"نمای کلی", tunnels:"تونل‌ها", xray:"Xray VLESS", relays:"مسیرها و پایش", "service-checks":"دسترسی کاربران", "gaming-dns":"DNS گیمینگ", host:"میزبان", servers:"سرورها و آرشیو", updates:"به‌روزرسانی پنل"};
let tunnels = [];
let selected;
let loading = false, refreshPending = false;
let sessionVersion = 0;
let retryCount = 0;
let refreshTimer;
function scheduleRefresh() {
  clearTimeout(refreshTimer);
  if (!document.hidden && !$("#workspace").hidden) {
    refreshTimer = setTimeout(refresh, Math.min(60000, 10000 * 2 ** retryCount));
  }
}
document.addEventListener("paqet-session-ended", () => {
  sessionVersion++;
  stopQueue = true;
  clearTimeout(refreshTimer);
  loading = false;
  retryCount = 0;
  picked.clear();
  tunnels = [];
  latestOverview = null;
  previousSample = undefined;
  for (const series of Object.values(history)) series.length = 0;
  $("#sync-warning").hidden = true;
  $("#bulk-result").hidden = true;
  $("#jump-results").replaceChildren();
  $("#jump-query").value = "";
  render();
  paintAccess(null);
});
function showWorkspace(demo) {
  $("#login").hidden = true;
  $("#workspace").hidden = false;
  $("#demo").hidden = !demo;
  $("#sidebar-host-label").textContent = demo ? "داده‌های نمایشی" : "میزبان محلی";
  $("#logout").hidden = demo;
  selectPage(pageFromLocation(), {history:false});
}
const picked = new Set();
let visibleServices = [];
let bulkRunning = false;
let stopQueue = false;
$("#halt-bulk").onclick = () => {
  stopQueue = true;
  $("#halt-bulk").disabled = true;
};

function renderSelection() {
  const header = $("#pick-visible");
  const count = visibleServices.filter((name) => picked.has(name)).length;
  header.checked = count > 0 && count === visibleServices.length;
  header.indeterminate = count > 0 && count < visibleServices.length;
  header.disabled = !visibleServices.length || bulkRunning;
  $("#bulk-actions").hidden = !picked.size;
  $("#bulk-count").textContent = digits.format(picked.size) + " تونل انتخاب شده" +
    (picked.size > count ? " · " + digits.format(picked.size - count) + " خارج از فیلتر" : "");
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
  const shown = new Set(visibleServices);
  const hidden = names.filter(name => !shown.has(name)).length;
  const warning = hidden ? digits.format(hidden) + " مورد خارج از فیلتر است. " : "";
  if ((action !== "start" || hidden) && !(await confirmAction(warning + "عملیات «" + form.elements.action.selectedOptions[0].text + "» روی " + digits.format(names.length) + " تونل اجرا شود؟", {ok:"اجرا", danger:action === "stop"}))) return;
  bulkRunning = true;
  stopQueue = false;
  $("#halt-bulk").hidden = false;
  $("#halt-bulk").disabled = false;
  for (const control of form.elements) control.disabled = true;
  render();
  const result = $("#bulk-result");
  result.hidden = false;
  let succeeded = 0;
  const failures = [];
  try {
    for (const [index, name] of names.entries()) {
      if (stopQueue || $("#workspace").hidden) break;
      result.textContent = "در حال اجرا · " + digits.format(index + 1) + " / " + digits.format(names.length);
      try {
        await tunnelChange(name,"action",{action});
        succeeded++;
        picked.delete(name);
      } catch (error) {
        failures.push(name + " — " + error.message);
        if ($("#workspace").hidden) break;
      }
    }
    const skipped = names.length - succeeded - failures.length;
    result.textContent = [digits.format(succeeded) + " موفق", ...(skipped ? [digits.format(skipped) + " اجرا نشد"] : []), ...failures].join("\n");
    await refresh();
  } finally {
    $("#halt-bulk").hidden = true;
    bulkRunning = false;
    for (const control of form.elements) control.disabled = false;
    render();
  }
};

function render() {
  const query = $("#query").value.trim().toLowerCase();
  const status = $("#status").value;
  const role = $("#role").value;
  const visible = matchingTunnels(tunnels, query, status, role, $("#order-by").value);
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
    const symbol = document.createElement("span");
    symbol.setAttribute("aria-hidden", "true");
    symbol.textContent = ({active:"✓", failed:"!", inactive:"Ⅱ", unregistered:"–"})[tunnel.state] || "…";
    badge.prepend(symbol);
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
  if ($("#workspace").hidden) return;
  if (loading) { refreshPending = true; return; }
  refreshPending = false;
  const version = sessionVersion;
  clearTimeout(refreshTimer);
  loading = true;
  $("#refresh").disabled = true;
  try {
    const overview = await api("overview");
    if (version !== sessionVersion) return;
    paintAccess(overview.checks);
    $("#sync-warning").hidden = true;
    retryCount = 0;
    latestOverview = overview;
    updateTransportAvailability(overview.quic);
    tunnels = overview.tunnels;
    paintWatch(overview,openDetails);
    pairOptions(tunnels);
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
    if (version !== sessionVersion) return;
    retryCount = Math.min(3, retryCount + 1);
    $("#sync-warning").hidden = false;
    $("#sync-warning").textContent = "همگام‌سازی ناموفق بود. آخرین داده‌ها ممکن است قدیمی باشند. تلاش بعدی تا " +
      digits.format(Math.min(60, 10 * 2 ** retryCount)) + " ثانیهٔ دیگر.";
    showError("#inventory-error", error.message);
    $("#sync-state").classList.add("stale");
    if ($("#host").hidden === false) toast(error.message, true);
  } finally {
    if (version === sessionVersion) {
      $("#refresh").disabled = false;
      loading = false;
      if (refreshPending) void refresh();
      else scheduleRefresh();
    }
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
  if (page === "resume") loadResume();
  if (page === "relays") loadRelays();
  if (page === "service-checks") loadServiceChecks();
  if (page === "xray") loadXrayService();
  if (page === "updates") loadUpdates();
  if (page === "host" && !$("#host-network").hidden) loadReport();
  if (page === "servers") {
    if (!$("#servers-paired").hidden) loadPair(tunnels);
    else if ($("#servers-archive").hidden) loadHosts();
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

document.addEventListener("click", event => {
  const button = event.target.closest("[data-section-tab]");
  if (!button) return;
  const root = button.closest("[data-sectioned]");
  const name = button.dataset.sectionTab;
  selectPanelView(root, name);
  if (root.id === "host" && name === "network") loadReport();
  if (root.id === "servers") {
    if (name === "paired") loadPair(tunnels);
    else if (name === "archive") loadArchives();
    else loadHosts();
  }
  if (root.id === "relays" && name === "routes") loadRelays();
  if (root.closest("#details") && name === "checks") loadCapture();
  if (root.closest("#details") && name === "journal") loadLogs();
});

document.addEventListener("invalid", event => {
  if (!event.target.closest("dialog")) return;
  for (let group = event.target.closest("details"); group; group = group.parentElement.closest("details")) {
    group.open = true;
  }
}, true);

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
  loadBackups();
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
    ["فاصله و مهلت زنده‌بودن", digits.format(report.kcp.keepalive) + " / " + digits.format(report.kcp.timeout) + " ثانیه", false],
    ["FEC", report.kcp.fec ? report.kcp.fec.join(" + ") : "خاموش", Boolean(report.kcp.fec)],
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
  $(".service-actions").hidden = $("#logs").hidden = !registered;
  $('[aria-controls="detail-journal"]').hidden=!registered;
  $('.service-actions [data-action="start"]').hidden=tunnel.state==="active";
  $('.service-actions [data-action="stop"]').hidden=tunnel.state==="inactive";
  $("#tuning").hidden=!tunnel.tunable;
  $("#wire-check").hidden=!tunnel.tunable;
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
let jobEpoch = 0;
document.addEventListener("paqet-session-ended", () => {jobEpoch++;});
function receipt(name, text) {
  if (name !== selected || !$("#details").open) return;
  const box = $("#tunnel-receipt");
  box.hidden = !text;
  box.textContent = text;
}
async function tunnelChange(name, operation, payload) {
  const request_id = Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2,"0")).join("");
  const epoch = jobEpoch;
  const deadline = Date.now()+300000;
  let delay = 300, missing = 0;
  receipt(name, "در حال ثبت درخواست…");
  try {
    let report;
    try {
      report = await api("tunnels/"+name+"/"+operation, {...payload, request_id});
    } catch (error) {
      if (!error.offline) throw error;
    }
    while (epoch===jobEpoch && Date.now()<deadline) {
      if (report?.status==="error") throw new Error(report.error);
      if (report?.status==="done") {
        const result = report.result;
        const message = result.changed===false ? "تغییری برای ذخیره وجود نداشت." :
          result.applied===false ? "فایل ذخیره شد. برای اجرا، سرویس را شروع کنید." :
          result.applied ? "فایل ذخیره و فعال‌بودن سرویس پس از راه‌اندازی بررسی شد." :
          ({start:"فعال بودن سرویس تأیید شد.", restart:"سرویس دوباره راه‌اندازی و وضعیت فعال تأیید شد.",
            stop:"توقف سرویس تأیید شد.",enable:"اجرای خودکار فعال شد.",disable:"اجرای خودکار غیرفعال شد."})[result.action] || "عملیات انجام شد.";
        receipt(name,message);
        return result;
      }
      if (report?.status==="unknown" && ++missing>=4) break;
      receipt(name,report?.status==="running" ? "در حال اجرای عملیات روی سرور…" :
        "ارتباط موقتاً قطع شد. در حال پیگیری نتیجه بدون اجرای دوبارهٔ فرمان…");
      await new Promise(resolve=>setTimeout(resolve,delay));
      if(epoch!==jobEpoch)break;
      try {
        report = await api("tunnel-jobs/"+request_id);
        delay = Math.min(1500, delay+200);
      } catch(error) {
        if(!error.offline)throw error;
        report=null;
        delay=Math.min(5000, delay*2);
      }
    }
    throw new Error("نتیجهٔ عملیات تأیید نشد. پیش از تلاش دوباره، وضعیت سرویس و فایل را بازخوانی کنید.");
  } catch(error) {
    receipt(name,"");
    throw error;
  }
}
let journal = null, logRequest = 0;
function renderLogs() {
  if (!journal) return;
  const search = $("#log-search").value.trim().toLowerCase();
  const pattern = {error:/error|warn|fail|fatal|timeout|refused|panic/i,restart:/start|stop|restart|exited|terminated|deactivated/i}[$("#log-filter").value];
  const lines = journal.logs.split("\n").filter(line=>line.trim() && (!pattern||pattern.test(line)) && line.toLowerCase().includes(search));
  const box = $("#logs");
  const bottom = box.scrollHeight-box.scrollTop-box.clientHeight<32;
  const message = lines.join("\n") || (journal.logs.trim() ? "نتیجه‌ای با این فیلتر نیست." : "رویدادی برای نمایش موجود نیست.");
  if (box.textContent!==message) {
    box.textContent=message;
    if(bottom)box.scrollTop=box.scrollHeight;
  }
  const current = tunnels.find(row=>row.name===selected);
  $("#log-info").hidden=!current?.tunable || ["info","debug"].includes(current.level);
  const label={journal:"journalctl",status:"systemctl status",demo:"نمایشی"}[journal.source];
  $("#log-status").textContent=[label,"سطح "+(current?.level||"none"),digits.format(lines.length)+" ردیف",journal.time,journal.notice].filter(Boolean).join(" · ");
}
async function loadLogs() {
  if (!$("#details").open || $("#detail-journal").hidden || $("#logs").hidden) return;
  const name=selected, current=++logRequest;
  $("#reload-logs").disabled=true;
  try {
    const report=await api("tunnels/"+name+"/logs");
    if (current!==logRequest || name!==selected) return;
    journal={...report,time:new Date().toLocaleTimeString("fa-IR")};
    renderLogs();
  } catch(error) {
    if(current===logRequest) {
      $("#log-status").textContent=error.message;
      if(!journal)$("#logs").textContent="دریافت گزارش ناموفق بود. دوباره تلاش کنید.";
    }
  } finally {if(current===logRequest)$("#reload-logs").disabled=false;}
}
$("#log-search").oninput=renderLogs;
$("#log-filter").onchange=renderLogs;
$("#log-live").onchange=()=>{if($("#log-live").checked)loadLogs();};
setInterval(()=>{
  if(!document.hidden && $("#log-live").checked && !$("#reload-logs").disabled)loadLogs();
},5000);
$("#log-info").onclick=async()=>{
  const name=selected;
  if (!await confirmAction("سطح گزارش به info تغییر کند؟ تونل فعال دوباره راه‌اندازی می‌شود.",{ok:"فعال کردن"}))return;
  $("#log-info").disabled=true;
  showError("#detail-error");
  try {
    const current=await api("tunnels/"+name+"/tune");
    await tunnelChange(name,"tune",{revision:current.revision,level:"info"});
    if (selected===name) tuning.open=false;
    await refresh();
    await loadLogs();
  } catch(error) {if(selected===name)showError("#detail-error",error.message);}
  finally {$("#log-info").disabled=false;}
};
const tuning = $("#tuning");
const tune = $("#tune-form");
const kcpFields = ["nodelay","interval","resend","nocongestion","rcvwnd","sndwnd","smuxbuf","streambuf",
  "dshard","pshard","smuxkalive","smuxktimeout","wdelay","acknodelay"];
for (const container of [$("#advanced-kcp"), $("#create-advanced-kcp")]) for (const key of kcpFields) {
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
  container.append(label);
}
function showManualKCP() {
  const manual = create.elements.mode.value === "manual";
  $("#create-manual").hidden = !manual;
  $("#create-advanced-kcp").querySelectorAll("input,select").forEach(field => { field.disabled = !manual; });
}
create.elements.mode.addEventListener("change", showManualKCP);
const manualKeys = ["nodelay","interval","resend","nocongestion","wdelay","acknodelay"];
const kcpLabels = {mtu:"MTU",mode:"حالت",conn:"اتصال‌ها",remote:"مقصد",level:"سطح گزارش",block:"رمزنگاری",
  nodelay:"تأخیر",interval:"فاصلهٔ ارسال (ms)",resend:"ارسال مجدد",nocongestion:"غیرفعال‌سازی کنترل ازدحام",
  rcvwnd:"پنجرهٔ دریافت",sndwnd:"پنجرهٔ ارسال",smuxbuf:"بافر SMUX",streambuf:"بافر جریان",
  dshard:"قطعهٔ داده",pshard:"قطعهٔ افزونه",smuxkalive:"ضربان (ثانیه)",smuxktimeout:"مهلت (ثانیه)",
  wdelay:"تأخیر نوشتن",acknodelay:"تأیید فوری"};
const ranges = {nodelay:2,interval:5000,resend:255,nocongestion:1,rcvwnd:32768,sndwnd:32768,
  dshard:255,pshard:255,smuxkalive:86400,smuxktimeout:86400};
for (const key of kcpFields) {
  const input=tune.elements[key];
  input.parentElement.firstChild.textContent=kcpLabels[key]+" · "+key;
  if(ranges[key])input.max=ranges[key];
}
let tuneSource, originalTune, readSequence=0;
function tuneDiff() {
  const manual=tune.elements.mode.value==="manual";
  for(const key of manualKeys)tune.elements[key].disabled=!manual;
  $("#tune-hint").textContent=manual ? "در حالت manual زمان‌بندی را خودتان تعیین می‌کنید." :
    "زمان‌بندی در این حالت با هسته است. برای ویرایش شش گزینهٔ زمان‌بندی، حالت manual را انتخاب کنید.";
  const changes = {};
  const labels = [];
  if(originalTune)for(const [field,value] of new FormData(tune)){
    if(value===originalTune[field])continue;
    changes[field]=value;
    labels.push((kcpLabels[field]||field)+"  "+(originalTune[field]||"پیش‌فرض")+" ← "+(value||"پیش‌فرض"));
  }
  $("#tune-changes").textContent=labels.join("  ·  ");
  $("#tune-changes").hidden=!labels.length;
  return changes;
}
async function readTuning() {
  const name=selected, seq=++readSequence;
  tuneSource=originalTune=null;
  $("#tune-fields").disabled=true;
  $("#tune-source").textContent="خواندن تنظیمات سرور…";
  showError("#detail-error");
  try {
    const row=await api("tunnels/"+name+"/tune");
    if(seq!==readSequence || name!==selected || !tuning.open)return;
    tune.reset();
    tuneSource=row;
    $("#tune-source").textContent=row.file;
    const elements=tune.elements;
    elements.mode.value=row.mode||"fast";
    elements.mtu.value=Number(row.mtu)||1350;
    elements.conn.value=Number(row.conn)||1;
    elements.remote.disabled=$("#tune-remote").hidden=row.role!=="client";
    elements.remote.value=row.endpoint;
    elements.block.options[0].textContent="حفظ "+row.block;
    elements.level.value=row.level;
    for(const key of ["tcpbuf","udpbuf","sockbuf"])elements[key].value=row.buffers[key]??"";
    for(const key of kcpFields)elements[key].value=row.advanced[key]??"";
    $("#tune-fields").disabled=false;
    for(const key of manualKeys)elements[key].disabled=false;
    originalTune=Object.fromEntries(new FormData(tune));
    tuneDiff();
  }catch(error){
    if(seq===readSequence) {
      $("#tune-source").textContent="خواندن فایل ناموفق بود";
      showError("#detail-error",error.message);
    }
  }
}
tune.oninput=tuneDiff;
tune.elements.mode.onchange=()=>{
  if(tune.elements.mode.value==="manual" && tuneSource){
    const mode=tuneSource.mode||"fast", low=["fast2","fast3"].includes(mode);
    const defaults=[low?1:0,({normal:40,fast:30,fast2:20,fast3:10})[mode]||30,2,1,!low,low];
    manualKeys.forEach((key,i)=>{if(!tune.elements[key].value)tune.elements[key].value=String(defaults[i]);});
  }
  tuneDiff();
};
$("#tune-read").onclick=readTuning;
tuning.addEventListener("toggle",()=>{if(tuning.open)readTuning();else readSequence++;});
tune.onsubmit=async event=>{
  event.preventDefault();
  if(!tuneSource)return;
  const name=selected, changes=tuneDiff(), revision=tuneSource.revision;
  if(!Object.keys(changes).length){receipt(name,"تغییری برای ذخیره وجود ندارد.");return;}
  if(["block","dshard","pshard","remote"].some(key=>key in changes) &&
      !await confirmAction("تغییر مقصد، رمزنگاری یا FEC ممکن است ارتباط را قطع کند. هماهنگی دو سمت را بررسی کرده‌اید؟",{ok:"اعمال تغییرات"}))return;
  $("#tune-fields").disabled=$("#tune-read").disabled=true;
  showError("#detail-error");
  try {
    await tunnelChange(name,"tune",{...changes,revision});
    if(name===selected)tuning.open=false;
    await refresh();
  }catch(error){if(selected===name)showError("#detail-error",error.message);}
  finally{$("#tune-read").disabled=false;if(name===selected && tuneSource)$("#tune-fields").disabled=false;}
};
// The peer file stays in the browser. Never include a key, fingerprint or IP.
const wireFields = {port:"پورت",block:"رمزنگاری",dshard:"FEC داده",pshard:"FEC افزونه",mode:"حالت",mtu:"MTU",conn:"اتصال‌ها"};
function validWire(record){
  return record?.format==="paqet-comparison-v1" && ["client","server"].includes(record.role)
    && typeof record.demo==="boolean" && Object.keys(record).length===10
    && ["normal","fast","fast2","fast3","manual",""].includes(record.mode)
    && ["aes","aes-128","aes-128-gcm","aes-192","salsa20","blowfish","twofish","cast5","3des","tea","xtea","xor","sm4","none","null"].includes(record.block)
    && record.port>0 && ["port","mtu","dshard","pshard","conn"].every(k=>Number.isInteger(record[k])&&record[k]>=0&&record[k]<=65535);
}
async function wireRecord(name){
  const row=await api("tunnels/"+name+"/tune");
  const record={format:"paqet-comparison-v1",role:row.role,demo:!!latestOverview.demo,
    port:Number(row.endpoint.split(":").at(-1)),block:row.block,
    dshard:row.advanced.dshard??0,pshard:row.advanced.pshard??0,
    mode:row.mode,mtu:Number(row.mtu),conn:Number(row.conn)};
  if(!validWire(record))throw Error("پارامترهای فایل محلی برای مقایسه معتبر نیستند.");
  return record;
}
$("#wire-export").onclick=async()=>{
  const name=selected;
  try{
    const record=await wireRecord(name);
    if(name===selected)downloadJson("paqet-comparison-"+record.role+".json",record);
  }catch(e){if(name===selected)$("#wire-result").textContent=e.message;}
};
$("#wire-import").onchange=async e=>{
  const name=selected, input=e.target, file=input.files[0];
  const output=$("#wire-result");
  output.textContent="";
  if(!file)return;
  try{
    const peer=await jsonFile(input);
    if(!validWire(peer))throw Error("فایل مقایسهٔ معتبر انتخاب کنید.");
    const local=await wireRecord(name);
    if(name!==selected || file!==input.files[0])return;
    if(local.role===peer.role||local.demo!==peer.demo)throw Error("یک سمت باید سرور و سمت دیگر کلاینت باشد. فایل واقعی و نمایشی قابل ترکیب نیستند.");
    const mismatch=Object.keys(wireFields).filter(k=>local[k]!==peer[k]);
    const describe=k=>wireFields[k]+" ("+(local[k]||"پیش‌فرض")+" / "+(peer[k]||"پیش‌فرض")+")";
    output.textContent=mismatch.length?"اختلاف‌ محلی / مقابل · "+mismatch.map(describe).join("، ")+
      (mismatch.some(k=>["block","dshard","pshard","port"].includes(k))?" · پورت، رمزنگاری و FEC را بررسی کنید.":" · تفاوت تنظیمات کارایی لزوماً خطا نیست.")
      :"هفت پارامتر عمومی یکسان‌اند. برای بررسی اتصال، آزمون پاسخ هسته را اجرا کنید.";
  }catch(error){if(name===selected&&file===input.files[0])output.textContent=error.message;}
};
let stabilityReport;
const stabilityPreset = $("#stability-preset");
const stabilityHints = {
  resilient:"سقف اولیهٔ MTU برابر ۱۲۸۰ و مهلت زنده‌بودن دست‌کم ۱۶ ثانیه است. قطع کوتاه مسیر فرصت بیشتری برای بازیابی دارد.",
  balanced:"حالت fast نقطهٔ شروع تونل تازه است. تعداد اتصال، رمزنگاری و تنظیمات FEC فعلی حفظ می‌شوند.",
  "low-latency":"fast3 ارسال مجدد را زودتر بررسی می‌کند. مصرف پردازنده و ترافیک کنترلی روی مسیر شلوغ می‌تواند بیشتر شود.",
  "low-overhead":"normal فاصلهٔ بیشتری بین به‌روزرسانی‌های KCP دارد و برای تونل کم‌فشار مناسب است.",
};

function clearStability() {
  stabilityReport = undefined;
  $("#stability-apply").hidden = true;
  $("#stability-result").textContent = "";
  $("#stability-hint").textContent = stabilityHints[stabilityPreset.value];
}
stabilityPreset.addEventListener("change", clearStability);

$("#stability-preview").onclick = async () => {
  const name = selected, button = $("#stability-preview"), output = $("#stability-result");
  const preset = stabilityPreset.value;
  clearStability();
  button.disabled = true;
  output.textContent = "در حال بررسی MTU و تنظیمات تونل…";
  try {
    const report = await api("tunnels/" + name + "/stability", {action:"preview", preset});
    if (name !== selected || preset !== stabilityPreset.value) return;
    stabilityReport = report;
    output.textContent = "فعلی " + report.before.mode + " · MTU " + report.before.mtu +
      " | پیشنهادی " + report.profile.mode + " · MTU " + report.profile.mtu;
    if (report.profile.smuxktimeout) {
      output.textContent += " · مهلت زنده‌بودن " + digits.format(report.profile.smuxktimeout) + " ثانیه";
    }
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
    await tunnelChange(name,"stability",{revision:report.revision,preset:report.preset,profile:report.profile});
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
  $("#wire-check").open=false;
  $("#wire-result").textContent="";
  $("#wire-import").value="";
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
  logRequest++;
  journal=null;
  $("#reload-logs").disabled=false;
  $("#log-info").hidden=true;
  $("#log-search").value="";
  $("#log-filter").value="all";
  $("#log-status").textContent="";
  $("#tunnel-receipt").hidden=true;
  $("#logs").textContent="در حال دریافت گزارش…";
  $("#details").showModal();
}
document.querySelectorAll(".service-actions button").forEach((button) => {
  button.onclick = async () => {
    const peers = document.querySelectorAll(".service-actions button");
    peers.forEach((peer) => { peer.disabled = true; });
    showError("#detail-error");
    try {
      await tunnelChange(selected,"action",{action:button.dataset.action});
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
    await tunnelChange(name,"network",{});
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
    showManualKCP();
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
    clearXrayProfiles();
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
    // Rebuild every page from the newly authenticated session.
    window.location.reload();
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
function reconnect() {
  if (!document.hidden && !$("#workspace").hidden) refresh();
}
window.addEventListener("online", reconnect);
document.addEventListener("visibilitychange", reconnect);

$("#peer-file").onchange = async (event) => {
  const field = event.target;
  const file = field.files[0];
  if (peerTransport) {
    for (const name of ["remote", "port", "key"]) create.elements[name].value = "";
    create.elements.mode.value = "fast";
    for (const name of ["mtu", "conn"]) create.elements[name].value = create.elements[name].defaultValue;
    for (const name of kcpFields) create.elements[name].value = "";
    showManualKCP();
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
    for (const name of kcpFields) create.elements[name].value = kcp[name] ?? "";
    showManualKCP();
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
      if(yamlRevision)await tunnelChange(data.name,"config",{...data,revision:yamlRevision});
      else await api("tunnels",data);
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
    await tunnelChange(forwardEdit.name,"forwards",{rules,revision:forwardEdit.revision});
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
let captureTimer;
let captureCall = 0;
async function loadCapture(action) {
  const name = selected;
  if (!name) return;
  const call = ++captureCall;
  const start = $("#start-capture"), stop = $("#stop-capture"), status = $("#capture-status");
  clearTimeout(captureTimer);
  const mark = $("#mark-capture");
  start.disabled = stop.disabled = mark.disabled = true;
  try {
    const {capture} = await api("tunnels/" + name + "/capture", action ? {action} : undefined);
    if (selected !== name || call !== captureCall) return;
    start.disabled = Boolean(capture?.active);
    stop.disabled = !capture?.active;
    const markers = capture?.markers || [];
    mark.disabled = !capture?.active || markers.length >= 30;
    $("#capture-markers").hidden = !markers.length;
    $("#capture-markers").textContent = markers.length ? digits.format(markers.length) +
      " قطعی علامت‌گذاری شد · آخرین علامت " + captureTime(markers.at(-1)) +
      (capture.active ? " · برای ثبت اتفاقات بعدی، ۱۵ ثانیه صبر کنید." : "") : "";
    status.textContent = capture
      ? (capture.active ? "ثبت در حال اجراست" : "ثبت پایان یافت") + " · " +
        digits.format(capture.samples.length) + " نمونه · شروع " +
        new Date(capture.started * 1000).toLocaleTimeString("fa-IR")
      : "برای شروع، دکمهٔ «شروع ثبت» را بزنید.";
    if (capture?.active && $("#details").open && !$("#detail-checks").hidden)
      captureTimer = setTimeout(() => loadCapture(), 2000);
  } catch (error) {
    if (selected !== name || call !== captureCall) return;
    status.textContent = error.message;
    if ($("#details").open && !$("#detail-checks").hidden)
      captureTimer = setTimeout(() => loadCapture(), 5000);
  }
}
$("#mark-capture").onclick = () => loadCapture("mark");
$("#start-capture").onclick = () => loadCapture("start");
$("#stop-capture").onclick = () => loadCapture("stop");
$("#details").addEventListener("close", () => { clearTimeout(captureTimer); ++captureCall; });
const captureTime = utc => new Date(utc * 1000).toLocaleTimeString("fa-IR");
const evidenceLabels = {
  mtu:"اندازهٔ بسته", timeout:"پایان مهلت", reset:"قطع جریان", refused:"رد اتصال یا نبود مسیر",
  socket_failure:"خطای سوکت", restart:"خطای سرویس یا راه‌اندازی مجدد", resource:"کمبود منابع",
};
function renderCaptureSummary(report) {
  const box = $("#support-summary");
  const analysis = report.analysis;
  box.replaceChildren();
  box.hidden = !analysis;
  if (!analysis) return;
  const line = (tag, text) => {
    const element = document.createElement(tag);
    element.textContent = text;
    box.append(element);
  };
  const observations = analysis.observations;
  function describeChanges(rows) {
    const sum = key => rows.reduce((total, row) => total + (row[key] || 0), 0);
    const changes = [
      ["راه‌اندازی مجدد", sum("restarts")],
      ["تغییر پردازه", sum("process_changed")],
      ["تغییر وضعیت", rows.filter(row => row.state).length],
      ["بستهٔ رهاشده", sum("rx_dropped") + sum("tx_dropped")],
      ["خطای رابط", sum("rx_errors") + sum("tx_errors")],
    ];
    return changes.filter(([, count]) => count).map(([label, count]) => digits.format(count) + " " + label);
  }
  line("h3", "خلاصهٔ ثبت قطعی");
  const issues = describeChanges(observations);
  line("p", issues.join(" · ") || "در نمونه‌های موجود تغییر سرویس یا افزایش خطای رابط مشاهده نشد.");
  if (!analysis.interface_intervals) line("p", "برای مقایسهٔ شمارنده‌های شبکه دادهٔ کافی وجود ندارد.");
  if (analysis.gaps || analysis.counter_resets || analysis.failed_samples) {
    line("p", "وقفهٔ نمونه‌برداری " + digits.format(analysis.gaps) + " · بازنشانی شمارنده‌ها " +
      digits.format(analysis.counter_resets) + " · خطای ثبت " + digits.format(analysis.failed_samples));
  }
  if (report.journal_events == null) line("p", "گزارش systemd در دسترس نبود.");
  if (analysis.windows.length) line("h4", "۱۵ ثانیه قبل و بعد از هر علامت");
  for (const window of analysis.windows) {
    const details = describeChanges(window.observations.map(index => observations[index]));
    for (const [category, count] of Object.entries(window.events)) {
      details.push((evidenceLabels[category] || category) + " × " + digits.format(count));
    }
    line("p", captureTime(window.utc) + " · " + digits.format(window.samples) + " نمونه · " +
      (details.join("، ") || "شاهد هم‌زمانی ثبت نشد"));
  }
  line("small", "شمارنده‌های شبکه مربوط به کل رابط سرورند. هم‌زمانی رویدادها به‌تنهایی علت قطعی را مشخص نمی‌کند.");
}

async function openSupportReport(event) {
  const name = selected;
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const report = await api("tunnels/" + name + "/diagnostic");
    if (name !== selected) return;
    if (!$("#details").open) return;
    supportReport = report;
    renderCaptureSummary(report);
    $("#support-text").textContent = JSON.stringify(report, null, 2);
    $("#support-dialog").showModal();
  } catch (error) {
    if (name === selected) showError("#detail-error", error.message);
  } finally { button.disabled = false; }
}
$("#share-diagnostic").onclick = $("#capture-report").onclick = openSupportReport;
$("#download-support").onclick = () => {
  if (supportReport) downloadJson("paqet-diagnostic-" + (supportReport.role || "host") + ".json", supportReport);
};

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

configureComparison({$, downloadJson});
configureWorkspace({pages, rows:() => tunnels, navigate:selectPage, open:openDetails, render});
configureGameVPN({ findGame, refresh: loadGameLibrary });
configureGamingDNS({
  get page() { return currentPage; },
  navigate: selectPage,
});
configureUpdates(selectPage);
configureRelays({
  get page() { return currentPage; },
  get tunnels() { return tunnels; },
  navigate: selectPage,
  refreshCreateForm: updateCreateMethod,
  returnToCreate() {
    $("#create-dialog").showModal();
    create.querySelector('[name="method"]:checked').focus();
  },
});

init();
