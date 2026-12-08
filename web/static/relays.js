import { $, api, confirmAction, digits, downloadJson, jsonFile, listButton, listEntry, selectPanelView, showError, toast } from "./ui.js";

let workspace;

function configureRelays(options) {
  workspace = options;
}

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
const pendingProfiles = new Map();
let quicAvailable;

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
  workspace.refreshCreateForm();
}

function openRelay(row, {role = "entry", method} = {}) {
  relayForm.reset();
  pendingProfiles.clear();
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
  for (const tunnel of workspace.tunnels.filter(tunnel => tunnel.role === "client" && tunnel.state === "active")) {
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
    if (workspace.page !== "relays") workspace.navigate("relays");
    openRelay(undefined, {role:"receiver"});
  };
}
$("#relay-method-back").onclick = () => {
  $("#relay-dialog").close();
  workspace.returnToCreate();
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
    const field = event.target;
    const file = field.files[0];
    const request = jsonFile(field);
    pendingProfiles.set(field, request);
    let profile;
    showError("#relay-form-error");
    try {
      const result = await request;
      if (result && result.format !== "paqet-" + kind + "-v1") {
        throw Error("فایل از گیرندهٔ " + kind.toUpperCase() + " صادر نشده است.");
      }
      profile = result;
    } catch (error) {
      if (pendingProfiles.get(field) === request) showError("#relay-form-error", error.message);
    }
    if (pendingProfiles.get(field) !== request) return;
    pendingProfiles.delete(field);
    if (field.files[0] !== file) return;
    if (kind === "quic") quicProfile = profile;
    else relayProfile = profile;
    updateRelayForm();
  };
}
relayForm.onsubmit = async (event) => {
  event.preventDefault();
  if (dualProfileLoading || pendingProfiles.size) return;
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
    if (!$("#relay-method-back").hidden && workspace.page !== "relays") workspace.navigate("relays");
    if (workspace.page === "relays") {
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

export { configureRelays, loadRelays, openRelay, quicAvailable, routeNames, updateTransportAvailability };
