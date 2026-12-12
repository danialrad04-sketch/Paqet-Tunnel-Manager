import { $, digits, toast } from "./ui.js";

const priorities = ["failed", "unregistered", "inactive", "activating", "deactivating", "reloading", "active"];
const natural = new Intl.Collator("fa", { numeric:true, sensitivity:"base" });
const normalize = value => String(value ?? "").trim().toLowerCase()
  .replace(/[۰-۹]/g, c => String(c.charCodeAt(0) - 1776))
  .replace(/[٠-٩]/g, c => String(c.charCodeAt(0) - 1632));

export function matchingTunnels(rows, query, state, role, sort) {
  const term = normalize(query);
  const items = rows.filter(row => (!state || row.state === state) && (!role || row.role === role)
    && normalize(row.name + " " + (row.endpoint || "")).includes(term));
  if (!sort) return items;
  return items.sort((a,b) => {
    if (sort === "state") {
      const diff = priorities.indexOf(a.state) - priorities.indexOf(b.state);
      if (diff) return diff;
    }
    if (sort === "role" && a.role !== b.role) return natural.compare(a.role, b.role);
    return natural.compare(a.name, b.name);
  });
}

export function paintAccess(checks) {
  const list = $("#triage-list");
  list.replaceChildren();
  const note = $("#triage-note");
  if (!checks || !(checks.stale + checks.fresh)) {
    note.textContent = "برای دیدن وضعیت، از گزارش مسیرها یک آزمون اجرا کنید.";
    return;
  }
  note.textContent = checks.failed ? "ابتدا مسیرهای ناموفق را بررسی کنید." :
    checks.unstable ? "برخی مسیرها چند بار تغییر وضعیت داده‌اند." :
    checks.stale ? "برای وضعیت فعلی، آزمون را تکرار کنید." : "آخرین آزمون‌های مسیرها موفق بودند.";
  for (const [label, value, tone] of [
    ["ناموفق", checks.failed, "bad"], ["نوسانی", checks.unstable, "warn"],
    ["قدیمی", checks.stale, "neutral"], ["موفق بدون نوسان", checks.fresh - checks.failed - checks.unstable, "ok"],
  ]) {
    const item = document.createElement("span");
    const number = document.createElement("b");
    number.textContent = digits.format(value);
    item.className = value ? tone : "neutral";
    item.append(number, label);
    list.append(item);
  }
}

export function configureWorkspace({pages, rows, navigate, open, render}) {
  const key = "paqet.inventory.filters.v1";
  const controls = ["status", "role", "order-by"].map(id => $("#" + id));
  const restore = $("#restore-view");
  function apply(values) {
    $("#query").value = "";
    controls.forEach(control => {
      const value = values[control.id];
      control.value = Array.from(control.options).some(option => option.value === value) ? value : "";
    });
    render();
  }
  try { restore.disabled = !localStorage.getItem(key); } catch { restore.disabled = true; }
  $("#save-view").onclick = () => {
    try {
      localStorage.setItem(key, JSON.stringify(Object.fromEntries(controls.map(c => [c.id, c.value]))));
      restore.disabled = false;
      toast("وضعیت، نقش و ترتیب در این مرورگر ذخیره شد.");
    } catch { toast("ذخیره در مرورگر در دسترس نیست.", true); }
  };
  restore.onclick = () => {
    try { apply(JSON.parse(localStorage.getItem(key)) || {}); }
    catch { toast("فیلتر ذخیره‌شده خوانده نشد.", true); }
  };
  $("#clear-view").onclick = () => apply({});
  $("#order-by").onchange = render;
  for (const metric of document.querySelectorAll("#metrics .metric")) {
    const state = metric.querySelector("strong").id;
    metric.onclick = () => {
      apply({status:state === "total" ? "" : state});
      navigate("tunnels", {focus:true});
    };
  }
  const dialog = $("#jump-dialog"), input = $("#jump-query"), results = $("#jump-results");
  function search() {
    const query = normalize(input.value);
    results.replaceChildren();
    function add(label, action) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn ghost";
      button.textContent = label;
      button.onclick = () => { dialog.close(); action(); };
      results.append(button);
    }
    for (const [page, label] of Object.entries(pages)) {
      if (normalize(label + " " + page).includes(query)) add(label, () => navigate(page, {focus:true}));
    }
    for (const row of matchingTunnels(rows(), query, "", "", "name").slice(0, 30)) {
      add("تونل · " + row.name, () => open(row.name));
    }
    const count = results.childElementCount;
    $("#jump-count").textContent = count ? digits.format(count) + " نتیجه نمایش داده شد" : "نتیجه‌ای پیدا نشد.";
  }
  $("#jump").onclick = () => {
    input.value = "";
    search();
    dialog.showModal();
    input.focus();
  };
  input.oninput = search;
  dialog.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      dialog.close();
      return;
    }
    if (event.key === "Enter" && event.target === input) {
      event.preventDefault();
      results.querySelector("button")?.click();
    }
    if (["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      const items = [input, ...results.querySelectorAll("button")];
      items[(items.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
    }
  });
  document.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && event.code === "KeyK" && !$("#workspace").hidden &&
        !document.querySelector("dialog[open]")) {
      event.preventDefault();
      $("#jump").click();
    }
  });
}
