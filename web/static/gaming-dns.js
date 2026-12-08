import { $, animateWorkspaceTabs, api, confirmAction, digits, downloadJson, icon, jsonFile, listButton, listEntry, showError, toast } from "./ui.js";
import { openGameProfile, populateGameOptions } from "./game-vpn.js";

let workspace;

function configureGamingDNS(options) {
  workspace = options;
}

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
let dnsRequest;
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
  const count = customers.filter(customer => customer.status === "active").length;
  $("#dns-count").hidden = origin;
  $("#dns-count").textContent = digits.format(count) + " اشتراک فعال";
  const lookup = $("#dns-lookup-customer");
  const selectedCustomer = lookup.value;
  lookup.replaceChildren(new Option("قواعد عمومی ورودی", ""),
    ...customers.map(row => new Option(row.label, row.id)));
  lookup.value = customers.some(row => row.id === selectedCustomer) ? selectedCustomer : "";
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

const accessNames = {dns:"DNS معمولی", doh:"DoH", https:"HTTPS", game:"UDP بازی"};
const subscriberStates = {active:"فعال", expiring:"انقضای نزدیک", exhausted:"حجم تمام‌شده",
  "meter-unavailable":"اختلال ثبت مصرف", expired:"منقضی", paused:"تعلیق‌شده"};
const shortDate = new Intl.DateTimeFormat("fa-IR", {dateStyle:"medium"});
const volumeNumber = new Intl.NumberFormat("fa-IR", {maximumFractionDigits:1});
const MIB = 1024 ** 2;

function formatVolume(bytes) {
  const units = ["بایت", "KiB", "MiB", "GiB", "TiB"];
  const order = bytes ? Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024))) : 0;
  return volumeNumber.format(bytes / 1024 ** order) + " " + units[order];
}

function timeLeft(seconds) {
  if (seconds <= 0) return "به پایان رسیده";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor(seconds % 86400 / 3600);
  if (days) return digits.format(days) + " روز" + (hours ? " و " + digits.format(hours) + " ساعت" : "");
  if (hours) return digits.format(hours) + " ساعت";
  return digits.format(Math.ceil(seconds / 60)) + " دقیقه";
}

function subscriberCard(row, data, packageNames, opened) {
  const card = $("#dns-customer-template").content.firstElementChild.cloneNode(true);
  const value = name => card.querySelector(`[data-value="${name}"]`);
  const button = name => card.querySelector(`[data-action="${name}"]`);
  const {usage, quota_bytes: limit, expires} = row;
  const status = row.expiring ? "expiring" : row.status;
  const end = new Date(expires * 1000);
  card.dataset.customerId = row.id;
  card.dataset.status = status;
  card.querySelector(".subscriber-symbol").innerHTML = icon("shield");
  value("name").textContent = row.label;
  value("plan").textContent = data.plans[row.plan]?.[0] || data.plans.custom[0];
  value("status").textContent = subscriberStates[status];
  value("time").textContent = timeLeft(row.remaining_seconds);
  value("expiry").dateTime = end.toISOString();
  value("expiry").textContent = shortDate.format(end);
  value("queries").textContent = usage.available ? digits.format(usage.queries) : "—";
  value("last-seen").textContent = usage.last_seen ? "آخرین مصرف «" + shortDate.format(usage.last_seen * 1000) + "»" : "بدون مصرف ثبت‌شده";
  value("used").textContent = usage.available ? formatVolume(usage.bytes) : "—";
  value("limit").textContent = limit === null ? "حجم نامحدود" : "سقف " + formatVolume(limit);
  value("remaining").textContent = limit !== null && usage.available ? formatVolume(usage.remaining_bytes) + " باقی‌مانده" : "";
  const progress = card.querySelector("progress");
  progress.hidden = limit === null || !usage.available;
  if (!progress.hidden) progress.value = Math.min(100, 100 * usage.bytes / limit);
  const addresses = subscriberAddresses(row);
  value("addresses").textContent = addresses.length ? "IP ثبت‌شده · " : "بدون IP ثبت‌شده";
  addresses.forEach((address, index) => {
    const ip = document.createElement("bdi");
    ip.textContent = address;
    if (index) value("addresses").append("، ");
    value("addresses").append(ip);
  });
  value("access").textContent = row.access.length ? row.access.map(key => accessNames[key]).join(" · ") : "دسترسی غیرفعال";
  value("packages").textContent = row.packages === null ? "همهٔ مسیرهای فعال سرویس" :
    row.packages.length ? row.packages.map(key => packageNames.get(key) || key).join("، ") : "بدون بستهٔ مسیر";
  for (const [channel, label] of Object.entries(accessNames)) {
    const detail = document.createElement("div");
    const term = document.createElement("dt");
    const amount = document.createElement("dd");
    term.textContent = label;
    amount.textContent = usage.available ? formatVolume(usage.channels[channel]) : "—";
    detail.append(term, amount);
    value("channels").append(detail);
  }
  card.querySelector(".subscriber-routing").open = Boolean(opened?.routing);
  card.querySelector(".subscriber-menu").open = Boolean(opened?.menu);
  card.querySelector(".subscriber-card-actions").hidden = Boolean(data.ops?.replica);
  button("edit").onclick = () => openDNSCustomer(row);
  button("deliver").hidden = !data.activation || !row.enabled || row.expired;
  button("deliver").onclick = () => copyDNSActivation(row);
  button("toggle").textContent = row.enabled ? "تعلیق اشتراک" : "فعال‌سازی اشتراک";
  button("toggle").onclick = () => changeDNSCustomer("toggle", row);
  button("revoke").hidden = !data.activation;
  button("revoke").onclick = async () => {
    if (await confirmAction("لینک‌های تحویل‌شده به این مشتری باطل شوند؟", {ok:"ابطال", danger:true})) await changeDNSCustomer("revoke", row);
  };
  button("delete").onclick = async () => {
    if (await confirmAction("اشتراک و آمار مصرف این مشتری حذف شود؟", {ok:"حذف", danger:true})) await changeDNSCustomer("delete", row);
  };
  return card;
}

function subscriberAddresses(row) {
  return [...new Set([...row.addresses, row.activation_ip].filter(Boolean))];
}

function renderDNSCustomers(data) {
  const {customers, plans, accounting} = data;
  const rows = $("#dns-customers");
  const planFilter = $("#dns-customer-plan");
  if (planFilter.options.length === 1) {
    for (const [key, plan] of Object.entries(plans)) planFilter.add(new Option(plan[0], key));
  }
  const query = $("#dns-customer-search").value.trim().toLocaleLowerCase("fa");
  const status = $("#dns-customer-filter").value;
  const sort = $("#dns-customer-sort").value;
  const selected = customers.filter(row => (!status || (status === "expiring" ? row.expiring : row.status === status))
    && (!planFilter.value || (row.plan || "custom") === planFilter.value)
    && [row.label, ...subscriberAddresses(row)].join(" ").toLocaleLowerCase("fa").includes(query));
  const ordering = {expiry:(a, b) => a.expires - b.expires, usage:(a, b) => b.usage.bytes - a.usage.bytes,
    name:(a, b) => a.label.localeCompare(b.label, "fa")};
  selected.sort(ordering[sort]);
  const opened = new Map([...rows.children].map(card => [card.dataset.customerId, {
    routing:card.querySelector(".subscriber-routing").open, menu:card.querySelector(".subscriber-menu").open,
  }]));
  const focus = document.activeElement;
  const focusedCard = focus?.closest(".subscriber-card");
  const packageNames = new Map(data.services.map(item => [item.id, item.label]));
  packageNames.set("custom", "مسیرهای سفارشی");
  rows.replaceChildren(...selected.map(row => subscriberCard(row, data, packageNames, opened.get(row.id))));
  if (focusedCard) {
    const nextCard = [...rows.children].find(card => card.dataset.customerId === focusedCard.dataset.customerId);
    const replacement = focus.dataset.action ? nextCard?.querySelector(`[data-action="${focus.dataset.action}"]`) :
      nextCard?.querySelector(".subscriber-routing summary");
    (replacement?.hidden === false ? replacement : $("#dns-customer-search")).focus({preventScroll:true});
  }
  $("#dns-sub-active").textContent = digits.format(customers.filter(row => row.status === "active").length);
  $("#dns-sub-expiring").textContent = digits.format(customers.filter(row => row.expiring).length);
  $("#dns-sub-exhausted").textContent = digits.format(customers.filter(row => row.status === "exhausted").length);
  $("#dns-sub-used").textContent = customers.some(row => !row.usage.available) ? "—" : formatVolume(accounting.total_bytes);
  $("#dns-add").hidden = Boolean(data.ops?.replica);
  $("#dns-customer-replica").hidden = !data.ops?.replica;
  $("#dns-delivery-help").hidden = Boolean(data.activation || !customers.length || data.ops?.replica);
  const meter = $("#dns-customer-meter");
  meter.hidden = !accounting.error;
  meter.textContent = accounting.error;
  const count = digits.format(selected.length) + " از " + digits.format(customers.length) + " اشتراک";
  if ($("#dns-customer-count").textContent !== count) $("#dns-customer-count").textContent = count;
  $("#dns-empty").textContent = customers.length ? "اشتراکی با این فیلترها پیدا نشد." : "هنوز اشتراکی ثبت نشده است.";
  $("#dns-empty").hidden = selected.length > 0;
}
for (const id of ["search", "filter", "plan", "sort"]) {
  $("#dns-customer-" + id).addEventListener(id === "search" ? "input" : "change", () => {
    if (dnsReport) renderDNSCustomers(dnsReport);
  });
}
$("#dns-customer-refresh").onclick = () => loadGamingDNS(false);

async function loadGamingDNS(updateSettings = true) {
  if (dnsRequest && !updateSettings) return;
  const request = api("gaming-dns");
  dnsRequest = request;
  try {
    const report = await request;
    if (dnsRequest === request) renderGamingDNS(report, updateSettings);
  } catch (error) {
    if (dnsRequest === request) showError("#dns-error", error.message);
  } finally {
    if (dnsRequest === request) dnsRequest = undefined;
  }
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
    const report = await api("gaming-dns", {action:"inspect-dns", host:form.elements.host.value.trim(),
      kind:form.elements.kind.value, customer:form.elements.customer.value || null});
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
  if (workspace.page === "gaming-dns" && $("#dns-certificate").disabled && !document.hidden) loadGamingDNS(false);
}, 3000);
setInterval(() => {
  if (workspace.page === "gaming-dns" && !document.hidden && ["overview", "diagnostics", "customers"].includes(dnsTab) &&
      !$("#dns-certificate").disabled && !dnsChecking && !$("#dns-customer-dialog").open &&
      !document.activeElement?.closest("#dns-activity, #dns-route-stats, #ops-evidence, #dns-customers, #dns-lookup")) loadGamingDNS(false);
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

const packageFields = $("#dns-customer-packages");
const packageToggle = dnsCustomerForm.elements.limit_packages;
packageToggle.onchange = () => { packageFields.hidden = !packageToggle.checked; };

function openDNSCustomer(row) {
  if (!dnsReport || dnsReport.ops?.replica) return;
  dnsCustomerID = row?.id;
  dnsCustomerForm.reset();
  const fields = dnsCustomerForm.elements;
  fields.plan.replaceChildren(...Object.entries(dnsReport.plans).map(([key, info]) => new Option(info[0], key)));
  fields.plan.value = row?.plan || (row ? "custom" : "monthly");
  fields.label.value = row?.label || "";
  fields.addresses.value = row?.addresses.join("\n") || "";
  fields.addresses.required = !dnsReport.activation;
  fields.days.value = row ? "" : dnsReport.plans[fields.plan.value]?.[1] ?? "";
  fields.days.required = !row;
  fields.quota_mib.value = row?.quota_bytes == null ? "" : row.quota_bytes / MIB;
  for (const checkbox of fields.access) checkbox.checked = !row || row.access.includes(checkbox.value);
  const scopes = row?.packages;
  packageToggle.checked = Array.isArray(scopes);
  const choices = dnsReport.services.filter(item => dnsReport.settings.services.includes(item.id) || scopes?.includes(item.id));
  choices.push({id:"custom", label:"مسیرهای سفارشی و UDP بدون بسته"});
  packageFields.replaceChildren(...choices.map(item => {
    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.name = "packages";
    checkbox.value = item.id;
    checkbox.checked = Boolean(scopes?.includes(item.id));
    label.append(checkbox, item.label);
    return label;
  }));
  packageToggle.onchange();
  $("#dns-customer-reset").hidden = !row;
  $("#dns-customer-title").textContent = row ? "ویرایش و تمدید اشتراک" : "صدور اشتراک جدید";
  $("#dns-customer-days-help").textContent = row ? "برای حفظ تاریخ فعلی خالی بگذارید." : "اعتبار از زمان صدور شروع می‌شود.";
  showError("#dns-customer-error");
  $("#dns-customer-dialog").showModal();
}
dnsCustomerForm.elements.plan.onchange = () => {
  if (!dnsCustomerID || !dnsCustomerForm.elements.days.value) {
    dnsCustomerForm.elements.days.value = dnsReport.plans[dnsCustomerForm.elements.plan.value]?.[1] ?? "";
  }
};
$("#dns-add").onclick = () => openDNSCustomer();
dnsCustomerForm.onsubmit = async event => {
  event.preventDefault();
  const button = dnsCustomerForm.querySelector("[type=submit]");
  const fields = new FormData(dnsCustomerForm);
  const {label, addresses, days, plan, quota_mib} = Object.fromEntries(fields);
  button.disabled = true;
  showError("#dns-customer-error");
  try {
    const report = await api("gaming-dns", {action:"save", id:dnsCustomerID, label, days, plan,
      quota_bytes:quota_mib === "" ? null : Math.round(Number(quota_mib) * MIB),
      access:fields.getAll("access"), packages:packageToggle.checked ? fields.getAll("packages") : null,
      reset_usage:fields.has("reset_usage"), addresses:addresses.trim().split(/[\s,،]+/).filter(Boolean)});
    $("#dns-customer-dialog").close();
    renderGamingDNS(report);
    toast("اشتراک ذخیره شد.");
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
    populateGameOptions(groups, gameLibrary.titles);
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
      workspace.navigate("gaming-dns");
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

function findGame(id) {
  return gameLibrary?.titles.find(game => game.id === id);
}

export { configureGamingDNS, findGame, loadGameLibrary, loadGamingDNS };
