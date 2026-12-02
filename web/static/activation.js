"use strict";

const expiry = document.querySelector("[data-local-expiry]");
if (expiry && expiry.dateTime) {
  try {
    expiry.textContent = new Intl.DateTimeFormat("fa-IR", {
      dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tehran",
    }).format(new Date(expiry.dateTime)) + " (تهران)";
  } catch {
    // The server-rendered date remains available.
  }
}

for (const button of document.querySelectorAll("[data-copy]")) {
  button.addEventListener("click", async () => {
    const field = document.getElementById(button.dataset.copy);
    const status = document.getElementById("copy-status");
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = "کپی شد.";
    } catch {
      field.focus();
      field.select();
      field.setSelectionRange(0, field.value.length);
      status.textContent = "آدرس انتخاب شد. گزینهٔ کپی دستگاه را بزن.";
    }
  });
}

const registration = document.querySelector("[data-registration]");
registration?.addEventListener("submit", () => {
  const button = registration.querySelector("button");
  button.disabled = true;
  button.textContent = "در حال ثبت IP…";
});
window.addEventListener("pageshow", event => {
  if (event.persisted && registration) {
    const button = registration.querySelector("button");
    button.disabled = false;
    button.textContent = "ثبت IP فعلی";
  }
});

const check = document.getElementById("check");
check?.addEventListener("click", async () => {
  const output = document.getElementById("result");
  check.disabled = true;
  output.dataset.state = "";
  output.textContent = "در حال پرس‌وجوی DNS…";
  // A DNS A question for example.org, with a fresh transaction ID.
  const query = Uint8Array.from([0,0,1,0,0,1,0,0,0,0,0,0,7,101,120,97,109,112,108,101,3,111,114,103,0,0,1,0,1]);
  crypto.getRandomValues(query.subarray(0, 2));
  const start = performance.now();
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(window.location.pathname + "/test", {
      method: "POST",
      headers: {"Content-Type": "application/dns-message"},
      body: query,
      cache: "no-store",
      signal: controller.signal,
    });
    if (response.status === 403) throw Error("IP این اینترنت برای همین اشتراک ثبت نشده یا اشتراک در دسترس نیست.");
    if (!response.ok) throw Error("آزمون کامل نشد. دوباره امتحان کن.");
    const packet = new Uint8Array(await response.arrayBuffer());
    if (packet.length < query.length || packet[0] !== query[0] || packet[1] !== query[1] ||
        !(packet[2] & 128) || (packet[3] & 15) || !(packet[6] || packet[7])) {
      throw Error("پاسخ معتبر DNS نرسید. اگر مشکل ادامه داشت با مدیر سرویس تماس بگیر.");
    }
    const elapsed = new Intl.NumberFormat("fa").format(Math.round(performance.now() - start));
    output.textContent = "آزمون موفق بود. پاسخ از همین شبکه در " + elapsed + " میلی‌ثانیه رسید.";
    output.dataset.state = "ok";
  } catch (error) {
    output.textContent = error.name === "AbortError" ? "مهلت آزمون تمام شد. شبکه را بررسی کن و دوباره امتحان کن." : error.message;
    output.dataset.state = "error";
  } finally {
    clearTimeout(deadline);
    check.disabled = false;
  }
});
