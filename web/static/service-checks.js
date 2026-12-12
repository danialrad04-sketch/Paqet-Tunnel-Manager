import { $, api, confirmAction, digits, downloadJson, showError, toast } from "./ui.js";

const FORM = $("#checks-form");
const RUN = $("#checks-run");
const FIELDS = ["pasarguard", "ingress", "dns", "query", "peer_port", "interval"];
const NAMES = {pasarguard:"سلامت پاسارگارد", ingress:"ورودی کاربران", dns:"DNS گیمینگ", peer_link:"اتصال پنل مقابل"};
const STAGES = {resolve:"DNS نام مقصد", tcp:"TCP", tls:"TLS", http:"HTTP /health", dns:"پاسخ DNS"};
let pending;
let busy;
let requestVersion = 0;
let pollTimer;
let latest;
let demo = false;
let state;
let clientReport;

function describe(container, tag, value, className = "") {
  const item = document.createElement(tag);
  item.textContent = value;
  item.className = className;
  container.append(item);
  return item;
}

function resultColumn(heading, results, detail) {
  const column = document.createElement("section");
  column.className = "card check-column";
  describe(column, "h3", heading);
  if (!results?.length) describe(column, "p", detail, "muted");
  for (const result of results || []) {
    const row = document.createElement("article");
    row.className = "check-result";
    row.dataset.state = result.ok === true ? "ok" : result.ok === false ? "failed" : "neutral";
    describe(row, "strong", NAMES[result.kind] || "آزمون");
    describe(row, "span", result.ok === true ? "موفق" : result.ok === false ? "ناموفق" : "نمایشی", "check-state");
    describe(row, "p", result.detail, "muted");
    const info = [STAGES[result.stage], result.status, result.address,
      result.ms == null ? "" : digits.format(result.ms) + " ms"].filter(Boolean);
    if (result.target) describe(row, "small", result.target).dir = "ltr";
    if (info.length) describe(row, "small", info.join(" · "));
    column.append(row);
  }
  return column;
}

function controls() {
  RUN.disabled = Boolean(busy || pending);
  FORM.querySelector("button").disabled = Boolean(busy);
  $("#checks-rotate").disabled = Boolean(busy);
  $("#checks-disable").disabled = Boolean(busy || !state?.receiver);
  $("#checks-export").disabled = !latest || Boolean(pending);
}

function renderClientReport() {
  const box = $("#checks-client-result");
  box.replaceChildren();
  if (!clientReport) return;
  const {target, ok, reason, stage, ms, tested} = clientReport;
  const expected = state?.settings.ingress;
  const same = expected && expected.replace(/\/$/, "") === target.replace(/\/$/, "");
  describe(box, "strong", ok ? "اتصال از دستگاه کاربر برقرار شد." : "آزمون دستگاه کاربر ناموفق بود.");
  describe(box, "p", [STAGES[stage], reason === "certificate" ? "گواهی تأیید نشد" : "", digits.format(ms) + " ms",
    new Date(tested * 1000).toLocaleString("fa-IR")].filter(Boolean).join(" · "), "muted");
  describe(box, "code", target).dir = "ltr";
  if (!same) describe(box, "p", "مقصد فایل با ورودی عمومی ذخیره‌شده در این پنل یکسان نیست.", "error");
}

$("#checks-client-file").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  clientReport = null;
  try {
    if (!file || file.size > 4096) throw Error();
    const report = JSON.parse(await file.text());
    if (report.format !== "paqet-client-access-v1" || typeof report.ok !== "boolean" ||
        typeof report.target !== "string" || !/^t(?:cp|ls):\/\/[a-z0-9.:-]{1,253}\/?$/i.test(report.target) ||
        !["resolve", "tcp", "tls"].includes(report.stage) || !Number.isInteger(report.ms) ||
        report.ms < 0 || !Number.isInteger(report.tested) || report.tested <= 0 ||
        report.tested > Math.ceil(Date.now() / 1000) + 3600) throw Error();
    clientReport = report;
    renderClientReport();
  } catch {
    $("#checks-client-result").textContent = "فایل گزارش دستگاه معتبر نیست.";
  }
});

function paintMonitor(data) {
  const {series, events, samples, error} = data.monitor;
  const interval = data.settings.interval;
  const minutes = interval ? digits.format(interval / 60) : "";
  $("#checks-monitor-status").textContent = data.demo ? "پایش دوره‌ای در حالت نمایشی اجرا نمی‌شود." :
    ((interval ? "هر " + minutes + " دقیقه" : "پایش دوره‌ای خاموش است") + " · " +
      digits.format(samples) + " آزمون ثبت‌شده");
  showError("#checks-monitor-error", error);
  const charts = $("#checks-monitor-series");
  charts.replaceChildren();
  for (const row of series) {
    const card = document.createElement("article");
    const role = row.scope === "local" ? "این سرور" : "پنل مقابل";
    describe(card, "strong", (NAMES[row.kind] || "آزمون") + " · " + role);
    describe(card, "code", row.target).dir = "ltr";
    if (row.kind !== "peer_link") {
      const meter = document.createElement("meter");
      meter.min = 0;
      meter.max = row.samples;
      meter.value = row.passed;
      meter.setAttribute("aria-label", "تعداد آزمون‌های موفق");
      card.append(meter);
    }
    const label = row.stale ? "نمونهٔ قدیمی" : !row.ok ? (row.flapping ? "ناموفق و نوسانی" : "ناموفق") : row.flapping ? "نوسانی" : "موفق";
    const tone = row.stale ? "muted" : !row.ok ? "check-down" : row.flapping ? "unstable" : "check-recovered";
    describe(card, "b", label + " · " + digits.format(row.success_pct) + "٪ موفق", tone);
    const strip = describe(card, "div", "", "sample-strip");
    strip.dir = "ltr";
    for (const point of row.recent) {
      const mark = describe(strip, "span", point.ok ? "✓" : "×", point.ok ? "pass" : "fail");
      const title = new Date(point.started * 1000).toLocaleString("fa-IR") + (point.ok ? " موفق" : " ناموفق");
      mark.title = title;
      mark.setAttribute("aria-label", title);
    }
    describe(card, "small", digits.format(row.passed) + " موفق از " + digits.format(row.samples) +
      " · آخرین نمونه " + new Date(row.started * 1000).toLocaleString("fa-IR"), "muted");
    if (row.median_ms != null) describe(card, "small", "میانه " + digits.format(row.median_ms) +
      " · صدک ۹۵ " + digits.format(row.p95_ms) + " میلی‌ثانیه");
    if (row.failures) describe(card, "small", digits.format(row.failures) + " شکست پیاپی", tone);
    if (row.downtime_s) describe(card, "small", "اختلال تخمینی " + digits.format(row.downtime_s) + " ثانیه");
    charts.append(card);
  }
  $("#export-health").disabled = !series.length;
  $("#export-health").onclick = () => {
    const routes = series.map(({scope, kind, samples, passed, median_ms, p95_ms, failures, flapping, stale, downtime_s, recent}) =>
      ({scope, kind, samples, passed, median_ms, p95_ms, failures, flapping, stale, downtime_s, recent}));
    downloadJson("paqet-health.json", {format:"paqet-health-v1", demo:data.demo, interval, routes});
  };
  if (!series.length) describe(charts, "p", "برای ساخت تاریخچه، اولین آزمون را اجرا کنید.", "muted");
  const list = $("#checks-events");
  list.replaceChildren();
  for (const event of events) {
    const entry = describe(list, "li", "");
    const time = new Date(event.started * 1000).toLocaleString("fa-IR");
    const scope = event.scope === "local" ? "این سرور" : "پنل مقابل";
    describe(entry, "strong", (event.ok ? "بازیابی" : "قطع") + " · " + NAMES[event.kind] + " · " + scope,
      event.ok ? "check-recovered" : "check-down");
    describe(entry, "code", event.target).dir = "ltr";
    describe(entry, "small", time, "muted");
  }
  if (!events.length) describe(list, "li", "تغییر وضعیت ثبت نشده است.", "muted");
}

function paint(data, updateFields) {
  state = data;
  demo = data.demo;
  const target = data.settings.ingress || "tcp://access.example.org:443";
  $("#checks-client-command").textContent = "python3 dns-check.py --endpoint " + target + " > access-report.json";
  renderClientReport();
  if (data.monitor) paintMonitor(data);
  const { current, history } = data;
  pending = Boolean(current?.pending);
  latest = current;
  if (updateFields) for (const name of FIELDS) FORM.elements[name].value = data.settings[name];
  FORM.elements.peer_key.placeholder = data.paired ? "کلید ذخیره شده است" : "";
  $("#checks-pair-status").textContent = data.paired ? "برای استفاده از کلید فعلی، این فیلد را خالی بگذارید." : "کلید را در پنل مقابل صادر کنید.";
  $("#checks-receiver").textContent = data.receiver ? "رابط خصوصی دریافت آزمون فعال است." : "رابط خصوصی دریافت آزمون غیرفعال است.";
  $("#checks-rotate").textContent = data.receiver ? "چرخاندن کلید گزارش" : "صدور کلید گزارش";
  const localMessage = pending ? "آزمون در حال اجراست…" :
    current ? "هنوز مقصد آزمون روی این سرور تنظیم نشده است." : "مقصدها را ذخیره و آزمون را اجرا کنید.";
  const remoteMessage = current?.peer?.detail || (pending && data.paired ? "در انتظار پاسخ همتا…" :
    data.paired ? "برای دریافت گزارش، آزمون را اجرا کنید." : "پنل مقابل هنوز متصل نیست.");
  $("#checks-results").replaceChildren(
    resultColumn("این سرور", current?.local, localMessage),
    resultColumn("پنل مقابل", current?.peer?.tests, remoteMessage),
  );
  $("#checks-history-box").hidden = !history.length;
  const list = $("#checks-history");
  list.replaceChildren();
  history.forEach(run => {
    const tests = [...(run.local || []), ...(run.peer?.tests || [])];
    const passed = tests.filter(test => test.ok).length;
    describe(list, "li", new Date(run.started * 1000).toLocaleString("fa-IR") +
      " · " + (tests.length ? digits.format(passed) + " موفق از " + digits.format(tests.length) : "بدون مقصد") +
      (run.peer?.ok === false ? " · اتصال همتا ناموفق" : ""));
  });
  controls();
  clearTimeout(pollTimer);
  if (pending || (!data.demo && (data.settings.interval || data.monitor?.samples))) pollTimer = setTimeout(() => {
    if (!$("#service-checks").hidden && !$("#workspace").hidden) loadServiceChecks(false);
  }, pending ? 900 : data.settings.interval ? 15000 : 60000);
}

export async function loadServiceChecks(updateFields = true) {
  const version = ++requestVersion;
  try {
    const data = await api("service-checks");
    if (version !== requestVersion) return;
    paint(data, updateFields);
    showError("#checks-error", data.error);
  } catch (error) {
    if (version !== requestVersion) return;
    pending = false;
    controls();
    showError("#checks-error", error.message);
  }
}

async function change(action, data = {}) {
  if (busy) return;
  busy = true;
  ++requestVersion;
  clearTimeout(pollTimer);
  controls();
  showError("#checks-error");
  try {
    const result = await api("service-checks", {action, ...data});
    if (action === "rotate") {
      $("#checks-key-box").hidden = false;
      $("#checks-key").value = result.key;
      $("#checks-key").focus();
      $("#checks-key").select();
    }
    if (action === "save") { FORM.elements.peer_key.value = ""; toast("مقصدها ذخیره شدند."); }
    if (action === "disable") { $("#checks-key-box").hidden = true; $("#checks-key").value = ""; }
  } catch (error) {
    showError("#checks-error", error.message);
    busy = false;
    controls();
    return;
  }
  busy = false;
  await loadServiceChecks(action === "save");
}

FORM.addEventListener("submit", event => {
  event.preventDefault();
  const values = Object.fromEntries([...new FormData(FORM)].map(([key, value]) => [key, value.trim()]));
  if (!values.peer_key) delete values.peer_key;
  change("save", values);
});
RUN.onclick = () => change("run");
$("#checks-rotate").onclick = async () => {
  if (await confirmAction("با صدور کلید تازه، کلید گزارش قبلی از کار می‌افتد.", {ok:"صدور کلید"})) change("rotate");
};
$("#checks-disable").onclick = async () => {
  if (await confirmAction("دسترسی پنل مقابل به آزمون این میزبان قطع شود؟", {ok:"قطع دسترسی", danger:true})) change("disable");
};
$("#checks-export").onclick = () => {
  if (latest) downloadJson("paqet-service-checks.json", {demo, ...latest});
};
