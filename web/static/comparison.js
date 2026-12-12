// Only counts, timestamps and known event categories enter the comparison.
const labels = {
  mtu:"اندازهٔ بسته", timeout:"پایان مهلت", reset:"قطع جریان", refused:"رد اتصال یا نبود مسیر",
  socket_failure:"خطای سوکت", restart:"خطای سرویس یا راه‌اندازی مجدد", resource:"کمبود منابع",
};
const counters = ["rx_dropped", "tx_dropped", "rx_errors", "tx_errors"];
const validTime = n => Number.isSafeInteger(n) && n > 0 && n < 253402300800;
const validCount = n => Number.isSafeInteger(n) && n >= 0;
const clock = new Intl.DateTimeFormat("fa-IR", {timeZone:"UTC", hour:"2-digit", minute:"2-digit", second:"2-digit", hourCycle:"h23"});
const stamp = t => clock.format(t * 1000);
const format = n => n.toLocaleString("fa-IR");

export function parseCapture(report) {
  const capture = report?.capture;
  if (report?.format !== "paqet-diagnostic-v2" || !Array.isArray(capture?.samples) || !capture.samples.length)
    throw Error("فایل گزارش قطعی با نمونه‌های ثبت‌شده انتخاب کنید.");
  const {samples, markers = []} = capture;
  const events = report.journal_events;
  if (capture.active) throw Error("ابتدا ثبت را پایان دهید و دوباره گزارش بگیرید.");
  if (!validTime(capture.started) || !validTime(capture.ended) || capture.ended < capture.started ||
      samples.length > 512 || samples.some((s, i) => !validTime(s?.utc) ||
        s.utc < capture.started || s.utc > capture.ended || (i && s.utc < samples[i-1].utc)) ||
      !Array.isArray(markers) || markers.length > 30 || markers.some(t => !validTime(t) || t < capture.started || t > capture.ended) ||
      (events != null && (!Array.isArray(events) || events.length > 240 ||
        events.some(e => !validTime(e?.utc) || !validCount(e.count) || typeof e.category !== "string" || !Object.hasOwn(labels, e.category)))))
    throw Error("زمان‌ها یا داده‌های گزارش معتبر نیستند.");
  return {samples, markers, events, demo:report.demo === true, role:report.role,
    start:capture.started, end:capture.ended};
}

export function overlap(a, b) {
  if (a.demo !== b.demo) throw Error("گزارش نمایشی و واقعی قابل مقایسه نیستند.");
  if (a.role === b.role && JSON.stringify(a) === JSON.stringify(b))
    throw Error("هر دو گزارش یکسان‌اند. فایل سرور دیگر را انتخاب کنید.");
  const start = Math.max(a.start, b.start), end = Math.min(a.end, b.end);
  if (end <= start) throw Error("زمان مشترک پیدا نشد. ساعت دو سرور و زمان شروع ثبت‌ها را بررسی کنید.");
  const markers = [...new Set([...a.markers, ...b.markers])].filter(t => t >= start && t <= end);
  return {start, end, markers:markers.sort((x,y) => x-y)};
}

export function summarize(report, start, end) {
  const rows = report.samples.filter(s => s.utc >= start && s.utc <= end);
  const result = {samples:rows.length, failed:rows.filter(s => s.error).length, resets:0, gaps:0,
    interfaces:0, units:0, drops:0, errors:0, restarts:0, pidChanges:0, log:report.events ? {} : null};
  for (let i=1; i<rows.length; i++) {
    const a=rows[i-1], b=rows[i];
    if (b.utc <= a.utc || b.utc-a.utc > 10) { result.gaps++; continue; }
    const previous = a.unit, current = b.unit;
    if (validCount(previous?.NRestarts) && validCount(current?.NRestarts)) {
      result.units++;
      result.restarts += Math.max(0, current.NRestarts - previous.NRestarts);
    }
    if (validCount(previous?.MainPID) && validCount(current?.MainPID) &&
        previous.MainPID && current.MainPID && previous.MainPID !== current.MainPID) result.pidChanges++;
    if (!counters.every(key => validCount(a.interface?.[key]) && validCount(b.interface?.[key]))) continue;
    const deltas = counters.map(key => b.interface[key]-a.interface[key]);
    if (deltas.some(n => n < 0)) { result.resets++; continue; }
    result.interfaces++;
    result.drops += deltas[0] + deltas[1];
    result.errors += deltas[2] + deltas[3];
  }
  for (const event of report.events || []) {
    if (event.utc >= start && event.utc <= end)
      result.log[event.category] = (result.log[event.category] || 0) + event.count;
  }
  return result;
}

export function configureComparison({$, downloadJson}) {
  const inputs = [$("#compare-ir"), $("#compare-foreign")];
  const output = $("#compare-result"), error = $("#compare-error"), slider = $("#compare-time");
  const select = $("#compare-marker");
  let generation = 0, pair, summary;
  function clear() {
    generation++;
    inputs.forEach(input => { input.value = ""; });
    output.hidden = true;
    error.textContent = "";
    pair = summary = null;
    $("#compare-cards").replaceChildren();
    select.replaceChildren();
  }
  $("#compare-clear").onclick = clear;
  document.addEventListener("paqet-session-ended", clear);
  function paint() {
    if (!pair) return;
    const center = Number(slider.value);
    const start = Math.max(pair.start, center-15), end = Math.min(pair.end, center+15);
    slider.setAttribute("aria-valuetext", stamp(center) + " UTC");
    select.value = pair.markers.includes(center) ? String(center) : "";
    $("#compare-window").textContent = stamp(start) + " — " + stamp(end) + " UTC";
    const cards = $("#compare-cards");
    cards.replaceChildren();
    summary = {format:"paqet-comparison-v1", demo:pair.ir.demo, center, start, end};
    for (const [side,title] of [["ir","ایران"],["foreign","خارج"]]) {
      const stats = summarize(pair[side], start, end);
      summary[side] = stats;
      const card = document.createElement("article");
      function line(tag, text, tone="") {
        const node = document.createElement(tag);
        node.textContent = text;
        node.className = tone;
        card.append(node);
      }
      line("h4", title + " · " + format(stats.samples) + " نمونه");
      if (stats.failed || stats.gaps || stats.resets || stats.samples < 2)
        line("p", "⚠ دادهٔ ناقص · خطای ثبت " + format(stats.failed) + " · وقفه " + format(stats.gaps) +
          " · بازنشانی شمارنده " + format(stats.resets), "compare-warning");
      line("p", stats.units ? "راه‌اندازی مجدد " + format(stats.restarts) : "وضعیت سرویس نامشخص");
      if (stats.pidChanges) line("p", "تغییر پردازه " + format(stats.pidChanges));
      line("p", stats.interfaces ? "افت بسته " + format(stats.drops) + " · خطای رابط " + format(stats.errors)
        : "شمارندهٔ قابل مقایسه موجود نیست");
      line("small", stats.log === null ? "لاگ در دسترس نبود" :
        Object.entries(stats.log).map(([key,n]) => labels[key] + " × " + format(n)).join("، ") || "رویداد دسته‌بندی‌شده‌ای در لاگ نیست");
      cards.append(card);
    }
  }
  slider.oninput = paint;
  select.onchange = () => { if (select.value) { slider.value = select.value; paint(); } };
  $("#compare-save").onclick = () => { if (summary) downloadJson("paqet-comparison.json", summary); };
  async function load() {
    const version = ++generation;
    pair = summary = null;
    output.hidden = true;
    error.textContent = "";
    if (!inputs.every(input => input.files.length)) return;
    try {
      const [ir,foreign] = await Promise.all(inputs.map(async input => {
        const file = input.files[0];
        if (file.size > 1024*1024) throw Error("حداکثر حجم هر گزارش یک مگابایت است.");
        let parsed;
        try { parsed = JSON.parse(await file.text()); }
        catch { throw Error("فایل JSON خوانده نشد."); }
        return parseCapture(parsed);
      }));
      if (version !== generation) return;
      pair = {ir,foreign,...overlap(ir,foreign)};
      select.replaceChildren(new Option("انتخاب دستی", ""));
      for (const marker of pair.markers) {
        const side = [ir.markers.includes(marker) && "ایران", foreign.markers.includes(marker) && "خارج"].filter(Boolean).join(" و ");
        select.add(new Option(side + " · " + stamp(marker), String(marker)));
      }
      select.disabled = !pair.markers.length;
      slider.min = pair.start;
      slider.max = pair.end;
      slider.value = pair.markers[0] ?? Math.floor((pair.start + pair.end)/2);
      $("#compare-coverage").textContent = (ir.demo ? "نمونهٔ نمایشی · " : "") +
        format(pair.end-pair.start) + " ثانیهٔ مشترک · " + format(pair.markers.length) + " زمان علامت‌گذاری‌شده";
      output.hidden = false;
      paint();
    } catch (issue) { if (version === generation) error.textContent = issue.message; }
  }
  inputs.forEach(input => input.onchange = load);
}
