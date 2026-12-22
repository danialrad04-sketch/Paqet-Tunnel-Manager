import { $, api, digits, downloadFile, downloadJson, jsonFile, showError, toast } from "./ui.js";

const form = $("#xray-profile-form");
const status = $("#xray-profile-status");
const downloads = $("#xray-profile-downloads");
const details = $("#xray-link-details");
const field = $("#xray-profile-links");
const managed = $("#xray-managed-form");
const fields = managed.elements;
const managedStatus = $("#xray-managed-status");
const managedError = "#xray-managed-error";
const modeNotes = {
  direct:"Xray روی همین میزبان اجرا می‌شود. در لینک‌ها IP یا دامنهٔ همین میزبان می‌آید.",
  outside:"Xray روی خارج و پشت Paqet اجرا می‌شود. پس از راه‌اندازی، فایل اتصال را به پنل ایران ببرید.",
  entry:"پنل ایران دو فوروارد TCP می‌سازد. در لینک مشتری فقط IP یا دامنهٔ عمومی ایران می‌آید.",
};
const addressLabels = {
  direct:"IP یا دامنهٔ عمومی همین سرور", outside:"IPv4 سرور خارج که کلاینت Paqet به آن وصل می‌شود",
  entry:"IP یا دامنهٔ عمومی ورودی ایران",
};
let bundle;
let revision = 0;
let sessionRevision = 0;
let managedState;
let poll;
let awaitingReceiver = false;
let operationPending = false;

function renderBundle(data) {
  bundle = data;
  details.open = false;
  field.value = "";
  downloads.hidden = false;
  $("#xray-download-receiver").hidden = !data.receiver;
  $("#xray-download-client").hidden = !data.client;
  $("#xray-download-links").hidden = !data.links;
  $("#xray-download-pair").hidden = !data.pair;
  details.hidden = !data.links;
  status.textContent = data.pair ? "فایل را دانلود و در پنل ایران وارد کنید." :
    digits.format(data.links.length) + " مسیر آمادهٔ دریافت است.";
}

export function clearXrayProfiles() {
  clearTimeout(quickTimer);
  $("#quick-host").value = "";
  $("#quick-result").hidden = true;
  revision++;
  sessionRevision++;
  clearTimeout(poll);
  awaitingReceiver = false;
  operationPending = false;
  managedState = undefined;
  bundle = undefined;
  field.value = "";
  details.open = false;
  downloads.hidden = true;
  form.reset();
  managed.reset();
  showError(managedError);
  showError("#xray-profile-error");
  status.textContent = "پس از ساخت کانفیگ، فایل‌ها آمادهٔ دانلود می‌شوند.";
}

function updateMode() {
  const mode = fields.mode.value;
  $("#xray-mode-note").textContent = modeNotes[mode];
  $("#xray-managed-address-label").textContent = addressLabels[mode];
  $("#xray-start-label").textContent = mode === "entry" ? "اتصال ورودی و ساخت لینک" : "نصب و اجرای گیرنده";
  for (const group of managed.querySelectorAll("[data-xray-modes]")) {
    group.hidden = !group.dataset.xrayModes.split(" ").includes(mode);
    for (const input of group.querySelectorAll("input,select")) input.disabled = group.hidden;
  }
  $("#xray-replace-wrap").hidden = mode === "entry" || !managedState?.receiver.mode;
  fields.replace.disabled = $("#xray-replace-wrap").hidden;
}

fields.mode.onchange = () => {
  fields.address.value = "";
  for (const name of ["native_port", "xor_port"]) {
    fields[name].value = fields.mode.value === "entry" ? "" : fields[name].defaultValue;
  }
  updateMode();
  suggestAddress();
  showError(managedError);
};
updateMode();

function suggestAddress() {
  if (fields.address.value || !managedState) return;
  const mode = fields.mode.value;
  if (mode === "outside") {
    const tunnel = managedState.tunnels.server.find(item => item.name === fields.server_tunnel.value);
    if (tunnel?.address) fields.address.value = tunnel.address;
  } else if (location.hostname.includes(".") && location.hostname !== "127.0.0.1") {
    fields.address.value = location.hostname;
  }
}
fields.server_tunnel.onchange = suggestAddress;

function setTunnelOptions(select, tunnels) {
  const selected = select.value;
  const placeholder = new Option(tunnels.length ? "تونل فعال را انتخاب کنید" : "تونل فعال پیدا نشد", "");
  select.replaceChildren(placeholder, ...tunnels.map(item => new Option(item.name + " · " + item.endpoint, item.name)));
  select.value = tunnels.some(item => item.name === selected) ? selected : tunnels.length === 1 ? tunnels[0].name : "";
}

function busy() {
  const disabled = operationPending || managedState?.job.state === "running";
  for (const control of [managed.querySelector("[type=submit]"), $("#xray-stop"), $("#xray-disconnect")]) {
    control.disabled = Boolean(disabled);
  }
}

function renderManaged(data) {
  const initial = !managedState;
  if (initial) {
    const {client, server} = data.tunnels;
    const iran = data.region === "ir" || (data.region !== "foreign" && client.length && !server.length);
    const outside = server.length && (data.region === "foreign" || !client.length);
    const mode = data.receiver.mode || (data.entry.address || iran ? "entry" : outside ? "outside" : "direct");
    fields.mode.value = mode;
    const config = mode === "entry" ? data.entry : data.receiver;
    fields.address.value = config.address || "";
    fields.native_port.value = config.ports?.[0] ?? (mode === "entry" ? "" : fields.native_port.defaultValue);
    fields.xor_port.value = config.ports?.[1] ?? (mode === "entry" ? "" : fields.xor_port.defaultValue);
    fields.http_host.value = config.http_host || "";
    fields.path.value = config.path || "/";
    fields.probe_url.value = config.probe_url || "";
  }
  managedState = data;
  updateMode();
  setTunnelOptions(fields.server_tunnel, data.tunnels.server);
  setTunnelOptions(fields.client_tunnel, data.tunnels.client);
  if (initial) {
    if (data.receiver.tunnel && data.tunnels.server.some(item => item.name === data.receiver.tunnel)) {
      fields.server_tunnel.value = data.receiver.tunnel;
    }
    if (data.entry.tunnel && data.tunnels.client.some(item => item.name === data.entry.tunnel)) {
      fields.client_tunnel.value = data.entry.tunnel;
    }
    suggestAddress();
  }
  const {receiver, entry, job} = data;
  managedStatus.textContent = job.message || (receiver.active || entry.active ? "پورت‌های ثبت‌شده آمادهٔ بررسی‌اند." :
    "هنوز گیرنده یا ورودی فعالی روی این پنل ثبت نشده است.");
  $("#xray-receiver-state").hidden = !receiver.mode;
  $("#xray-entry-state").hidden = !entry.address;
  $("#xray-network-note").hidden = !receiver.active && !entry.active;
  $("#xray-receiver-info").textContent = receiver.mode ?
    (receiver.active ? "گیرنده فعال" : "گیرنده متوقف") + " · " + receiver.address + " · " + receiver.ports.join(" / ") : "";
  $("#xray-entry-info").textContent = entry.address ?
    (entry.active ? "ورودی ایران فعال" : "ورودی ایران غیرفعال") + " · " + entry.address + " · " + entry.ports.join(" / ") : "";
  $("#xray-receiver-export-label").textContent = receiver.mode === "outside" ? "فایل اتصال برای ایران" : "لینک‌های اتصال مستقیم";
  $("#xray-stop").hidden = !receiver.active;
  busy();
  clearTimeout(poll);
  if (job.state === "running") poll = setTimeout(loadXrayService, 1500);
  else if (awaitingReceiver && job.state === "ready") {
    awaitingReceiver = false;
    void getExports("receiver");
  } else awaitingReceiver = false;
}

export async function loadXrayService() {
  void quickTunnel("status");
  const session = sessionRevision;
  try {
    const data = await api("xray-service");
    if (session === sessionRevision && !operationPending) renderManaged(data);
  } catch (error) {
    if (session !== sessionRevision) return;
    showError(managedError, error.message);
    if (managedState?.job.state === "running") poll = setTimeout(loadXrayService, 2500);
  }
}

async function getExports(role) {
  const session = sessionRevision;
  try {
    const data = await api("xray-service", {action:"export", role});
    if (session === sessionRevision) renderBundle(data);
  } catch (error) {
    if (session === sessionRevision) showError(managedError, error.message);
  }
}

async function operation(payload) {
  const session = sessionRevision;
  showError(managedError);
  operationPending = true;
  busy();
  try {
    if (payload.action === "start") awaitingReceiver = true;
    const data = await api("xray-service", payload);
    if (session !== sessionRevision) return;
    renderManaged(data);
    if (payload.action === "connect") await getExports("entry");
  } catch (error) {
    if (session !== sessionRevision) return;
    awaitingReceiver = false;
    showError(managedError, error.message);
  } finally {
    if (session === sessionRevision) {
      operationPending = false;
      busy();
    }
  }
}

managed.onsubmit = async event => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(managed));
  data.address = data.address.trim();
  data.http_host = data.http_host?.trim();
  data.probe_url = data.probe_url?.trim();
  data.tunnel = data.mode === "entry" ? data.client_tunnel : data.server_tunnel;
  data.replace = fields.replace.checked;
  delete data.client_tunnel;
  delete data.server_tunnel;
  try {
    if (data.mode === "entry") {
      data.pair = await jsonFile($("#xray-pair-input"));
      await operation({...data, action:"connect"});
    } else await operation({...data, action:"start"});
  } catch (error) { showError(managedError, error.message); }
};

$("#xray-receiver-export").onclick = () => getExports("receiver");
$("#xray-entry-export").onclick = () => getExports("entry");
$("#xray-stop").onclick = () => operation({action:"stop"});
$("#xray-disconnect").onclick = () => operation({action:"disconnect"});

form.onsubmit = async event => {
  event.preventDefault();
  const button = form.querySelector("[type=submit]");
  const current = ++revision;
  const data = Object.fromEntries(new FormData(form));
  data.nodes = data.nodes.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  data.http_host = data.http_host.trim();
  data.probe_url = data.probe_url.trim();
  button.disabled = true;
  showError("#xray-profile-error");
  try {
    const result = await api("xray-profiles", data);
    if (revision === current) renderBundle(result);
  } catch (error) {
    if (revision === current) showError("#xray-profile-error", error.message);
  } finally {
    button.disabled = false;
  }
};

$("#xray-download-pair").onclick = () => downloadJson("xray-pairing.json", bundle.pair);
$("#xray-download-receiver").onclick = () => downloadJson("receiver.json", bundle.receiver);
$("#xray-download-client").onclick = () => downloadJson("client.json", bundle.client);
$("#xray-download-links").onclick = () => downloadFile("subscription-links.txt", linkText(), "text/plain;charset=utf-8");

function linkText() {
  return bundle.links.join("\n") + "\n";
}

details.addEventListener("toggle", () => {
  field.value = details.open && bundle?.links ? linkText() : "";
});

$("#xray-copy-links").onclick = async () => {
  try {
    await navigator.clipboard.writeText(linkText());
    toast("لینک‌های VLESS کپی شدند.");
  } catch {
    field.focus();
    field.select();
    toast("لینک‌ها انتخاب شدند. گزینهٔ کپی دستگاه را بزنید.");
  }
};

let quickTimer;
let quickBusy = false;
async function quickTunnel(action) {
  if (quickBusy || $("#xray").hidden) return;
  const session = sessionRevision;
  const state = $("#quick-state");
  const controls = document.querySelectorAll("#quick-actions button");
  clearTimeout(quickTimer);
  quickBusy = true;
  controls.forEach(button => button.disabled = true);
  if (action === "start") state.textContent = "در حال بررسی ورودی و نصب cloudflared…";
  try {
    let data;
    let interrupted = false;
    try {
      data = await api("xray-connector", action === "status" ? undefined : {action});
    } catch (error) {
      if (!error.offline || session !== sessionRevision) throw error;
      // A lost POST response does not imply the server rejected the action.
      interrupted = action !== "status";
      try {
        data = await api("quick-tunnel");
      } catch (probe) {
        if (!probe.offline || session !== sessionRevision) throw probe;
        const login = await api("session");
        if (!login.authenticated) throw new Error("نشست پایان یافته است. دوباره وارد پنل شوید.");
        throw new Error("پنل پاسخ داد، اما هر دو مسیر وضعیت تونل قطع شدند. در پنجره خصوصی بدون افزونه امتحان کنید و مسیرهای /api/xray-connector و /api/quick-tunnel را در پراکسی بررسی کنید.");
      }
    }
    if (session !== sessionRevision) return;
    if (data.state === "installing") {
      $("#quick-result").hidden = true;
      state.textContent = data.progress + "…";
      quickTimer = setTimeout(() => quickTunnel("status"), 2000);
      return;
    }
    const running = ["active", "activating"].includes(data.state);
    $("#quick-host").value = data.host;
    $("#quick-result").hidden = !data.host;
    state.textContent = data.failure ? data.failure : data.state === "demo" ? "در حالت نمایشی در دسترس نیست." :
      (data.origin ? "ورودی محلی پاسخ داد. " : "ورودی محلی در دسترس نیست. ") +
      (data.host ? "آدرس صادر شده است. اتصال را با کاربر واقعی تست کنید." :
        running ? "منتظر آدرس Cloudflare…" : "سرویس خاموش است یا اجرا نشد.");
    if (interrupted) {
      state.textContent = "پاسخ فرمان دریافت نشد. " + state.textContent;
      quickTimer = setTimeout(() => quickTunnel("status"), 3000);
    } else if (running) quickTimer = setTimeout(() => quickTunnel("status"), data.host ? 30000 : 4000);
  } catch (error) {
    if (session === sessionRevision) {
      $("#quick-result").hidden = true;
      state.textContent = error.message;
      if (error.offline) quickTimer = setTimeout(() => quickTunnel("status"), 5000);
    }
  } finally {
    controls.forEach(button => button.disabled = false);
    quickBusy = false;
  }
}
document.querySelectorAll("#quick-actions button").forEach(button => {
  button.addEventListener("click", () => quickTunnel(button.dataset.quick));
});
$("#quick-host").addEventListener("click", event => event.target.select());
