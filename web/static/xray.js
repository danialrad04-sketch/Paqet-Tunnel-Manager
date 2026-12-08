import { $, api, digits, downloadFile, downloadJson, showError, toast } from "./ui.js";

const form = $("#xray-profile-form");
const status = $("#xray-profile-status");
const downloads = $("#xray-profile-downloads");
const details = $("#xray-link-details");
const field = $("#xray-profile-links");
let bundle;
let revision = 0;

export function clearXrayProfiles() {
  revision++;
  bundle = undefined;
  field.value = "";
  details.open = false;
  downloads.hidden = true;
  form.reset();
  showError("#xray-profile-error");
  status.textContent = "پس از ساخت کانفیگ، فایل‌ها آمادهٔ دانلود می‌شوند.";
}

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
    if (revision !== current) return;
    bundle = result;
    details.open = false;
    field.value = "";
    downloads.hidden = false;
    status.textContent = digits.format(bundle.links.length) + " مسیر برای " + digits.format(data.nodes.length) + " گره آمادهٔ دریافت است.";
  } catch (error) {
    if (revision === current) showError("#xray-profile-error", error.message);
  } finally {
    button.disabled = false;
  }
};

$("#xray-download-receiver").onclick = () => downloadJson("receiver.json", bundle.receiver);
$("#xray-download-client").onclick = () => downloadJson("client.json", bundle.client);
$("#xray-download-links").onclick = () => downloadFile("subscription-links.txt", linkText(), "text/plain;charset=utf-8");

function linkText() {
  return bundle.links.join("\n") + "\n";
}

details.addEventListener("toggle", () => {
  field.value = details.open && bundle ? linkText() : "";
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
