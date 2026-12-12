import { $, api, icon, labelButton, selectPanelView, showError } from "./ui.js";

let navigate;

function configureUpdates(selectPage) {
  navigate = selectPage;
}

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
  install:"موتور Resume و پنل در حال نصب و بررسی هستند.",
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
    "پنل و موتور Resume روی همین سرور به‌روز می‌شوند. فایل‌های خراب موتور هم با همین دکمه تعمیر می‌شوند. پنل هنگام نصب دوباره راه‌اندازی می‌شود.";
  $("#resume-release-state").textContent = demo ? "پیش‌نمایش" : model.resume_ready ?
    "نصب و صحت فایل‌ها تأیید شد" : "نیاز به نصب یا تعمیر خودکار";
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
    text = model.resume_ready ? "پنل و موتور Resume آماده‌اند." : "برای تعمیر موتور دوباره بررسی و نصب را بزنید.";
  } else if (check.status === "current") {
    status = "ok";
    text = model.resume_ready ? "پنل و موتور به‌روز هستند." : "برای تعمیر موتور بررسی و نصب را بزنید.";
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
      navigate("updates");
      selectPanelView($("#updates"), "status");
    }
    return;
  }
  updateSubmitting = true;
  updateCheck.disabled = true;
  if (openPage) {
    navigate("updates");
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

export { configureUpdates, loadUpdates };
