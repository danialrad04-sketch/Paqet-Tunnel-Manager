import { $, api, confirmAction, downloadJson, jsonFile, listButton, listEntry, selectPanelView, showError } from "./ui.js";

let catalog;

function configureGameVPN(options) {
  catalog = options;
}

const vpnGatewayForm = $("#vpn-gateway-form");
const vpnIngressForm = $("#vpn-ingress-form");
const vpnClientForm = $("#vpn-client-form");
const vpnProtocol = {wireguard:"WireGuard", openvpn:"OpenVPN"};
let vpnData;
let vpnEntryFile;

function syncVPNRouting() {
  const form = vpnClientForm.elements;
  const sdr = form.routing.querySelector('[value="sdr"]');
  sdr.hidden = sdr.disabled = form.game.value !== "cs2";
  if (sdr.disabled && form.routing.value === "sdr") form.routing.value = "auto";
  $("#vpn-sdr-note").hidden = form.routing.value !== "sdr";
  const split = form.routing.value === "split";
  form.routes.disabled = !split;
  form.routes.required = split;
  $("#vpn-client-routes").hidden = !split;
}
vpnClientForm.elements.routing.onchange = syncVPNRouting;
vpnClientForm.elements.game.onchange = event => {
  const game = catalog.findGame(event.target.value);
  vpnClientForm.elements.label.placeholder = game?.title || "رایانهٔ بازی";
  vpnClientForm.elements.label.required = !game;
  syncVPNRouting();
};


function vpnOptions(field, items, placeholder, initial) {
  const previous = field.value || initial;
  field.replaceChildren(new Option(placeholder, ""), ...items.map(([id, label]) => new Option(label, id)));
  if (items.some(([id]) => id === previous)) field.value = previous;
  else if (items.length === 1) field.value = items[0][0];
}

function renderGameVPN(data) {
  vpnData = data;
  const {gateway, ingress, tunnels, clients} = data;
  vpnOptions(vpnGatewayForm.elements.tunnel, tunnels.server.map(row => [row.name, row.name + " · " + row.endpoint]), "تونل سرور فعال", gateway.tunnel);
  vpnOptions(vpnIngressForm.elements.tunnel, tunnels.client.map(row => [row.name, row.name + " · " + row.endpoint]), "تونل کلاینت فعال", ingress.tunnel);
  const endpoint = vpnIngressForm.elements.address;
  if (!endpoint.value && ingress.address) endpoint.value = ingress.address;
  if (gateway.address && !vpnGatewayForm.elements.address.value) vpnGatewayForm.elements.address.value = gateway.address;
  if (!vpnGatewayForm.dataset.loaded && gateway.protocols?.length) {
    for (const option of vpnGatewayForm.elements.protocols) option.checked = gateway.protocols.includes(option.value);
  }
  vpnGatewayForm.dataset.loaded = "1";
  for (const [kind, port] of Object.entries(ingress.ports || {})) {
    if (!vpnIngressForm.elements[kind].dataset.edited) vpnIngressForm.elements[kind].value = port;
  }
  $("#vpn-pairing-file").hidden = $("#vpn-stop-gateway").hidden = !gateway.protocols?.length;
  $("#vpn-ingress-file").hidden = !ingress.address;
  $("#vpn-disconnect").hidden = !ingress.address;
  const status = $("#vpn-status-list");
  status.replaceChildren();
  listEntry(status, "ورودی Paqet", ingress.address ? ingress.address + " · " + (ingress.active ? "فوروارد ثبت و تونل فعال است" : "فوروارد یا تونل نیاز به بررسی دارد") : "ورودی تنظیم نشده است");
  for (const kind of Object.keys(vpnProtocol)) {
    const running = gateway.services[kind];
    const state = running === undefined ? "راه‌اندازی نشده" : running ? (data.demo ? "فعال در نسخهٔ نمایشی" : "فعال") : "متوقف";
    listEntry(status, vpnProtocol[kind] + " · " + state, "نشانی آزمون پس از اتصال " + data.test[kind]);
  }

  vpnOptions(vpnClientForm.elements.protocol, (gateway.protocols || []).map(kind => [kind, vpnProtocol[kind]]),
    "پروتکل فعال روی گیرنده");
  fillVPNClientEndpoint();
  const clientList = $("#vpn-client-list");
  clientList.replaceChildren();
  for (const client of clients) {
    const state = client.protocol === "wireguard" ?
      (client.handshake ? "آخرین دست‌دهی " + new Date(client.handshake * 1000).toLocaleString("fa-IR") : "در انتظار دست‌دهی") :
      (client.online ? "متصل" : "قطع");
    const title = [client.label, client.game && client.game !== client.label && client.game, vpnProtocol[client.protocol]];
    const line = listEntry(clientList, title.filter(Boolean).join(" · "), client.ip + " · " + state);
    listButton(line, "ابطال", async () => {
      if (!await confirmAction(client.protocol === "openvpn" ?
        "پروفایل باطل شود؟ سرویس OpenVPN یک بار راه‌اندازی مجدد می‌شود." : "پروفایل باطل شود؟",
      {ok:"ابطال", danger:true})) return;
      await runVPNAction({action:"revoke", id:client.id}, "پروفایل باطل شد.");
    });
  }
  if (!clients.length) listEntry(clientList, "هنوز پروفایلی ساخته نشده است.");
}

async function loadGameVPN() {
  const button = $("#vpn-refresh");
  button.disabled = true;
  try { renderGameVPN(await api("game-vpn")); }
  catch (error) { showError("#vpn-result", error.message); }
  finally { button.disabled = false; }
}
$("#vpn-refresh").onclick = () => {
  loadGameVPN();
  catalog.refresh();
};

function fillVPNClientEndpoint(force = false) {
  const {protocol, address, port} = vpnClientForm.elements;
  const entry = vpnEntryFile || vpnData?.ingress;
  if (entry?.address && (force || !address.value)) address.value = entry.address;
  if (force || !port.value) port.value = entry?.ports?.[protocol.value] || vpnData?.defaults?.[protocol.value] || "";
}
vpnClientForm.elements.protocol.onchange = () => fillVPNClientEndpoint(true);
for (const kind of Object.keys(vpnProtocol)) {
  vpnIngressForm.elements[kind].oninput = event => { event.target.dataset.edited = "1"; };
}
$("#vpn-client-entry").onchange = async event => {
  try {
    const file = await jsonFile(event.target);
    if (!file || file.format !== "paqet-game-entry-v1") throw Error("فایل نشانی ورودی معتبر نیست.");
    vpnEntryFile = file;
    fillVPNClientEndpoint(true);
    showError("#vpn-result");
  } catch (error) { showError("#vpn-result", error.message); }
};

async function runVPNAction(data, message) {
  showError("#vpn-result", "در حال انجام…");
  try {
    const result = await api("game-vpn", data);
    if (data.action === "client") {
      const link = document.createElement("a");
      link.download = result.name;
      link.href = URL.createObjectURL(new Blob([result.config], {type:"text/plain"}));
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      $("#vpn-client-editor").open = false;
      vpnClientForm.elements.label.value = "";
      await loadGameVPN();
    } else if (data.action === "pairing-file") downloadJson("paqet-game-gateway.json", result);
    else renderGameVPN(result);
    showError("#vpn-result", message);
    return true;
  } catch (error) { showError("#vpn-result", error.message); return false; }
}

for (const [form, action, message] of [
  [vpnGatewayForm, "gateway", "گیرنده آماده است. فایل جفت‌سازی را برای پنل ایران بگیر."],
  [vpnIngressForm, "ingress", "فوروارد UDP ثبت شد. فایل نشانی را در پنل خارج برای ساخت پروفایل وارد کن."],
  [vpnClientForm, "client", "پروفایل ساخته شد. فایل را برای همین دستگاه نگه دار."],
]) {
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector("[type=submit]");
    button.disabled = true;
    try {
      const fields = new FormData(form);
      const data = Object.fromEntries(fields);
      if (action === "gateway") data.protocols = fields.getAll("protocols");
      if (action === "ingress") data.profile = await jsonFile($("#vpn-pairing-input"));
      await runVPNAction({...data, action}, message);
    } catch (error) { showError("#vpn-result", error.message); }
    finally { button.disabled = false; }
  };
}
$("#vpn-pairing-file").onclick = () => runVPNAction({action:"pairing-file"}, "فایل جفت‌سازی آماده شد.");
$("#vpn-ingress-file").onclick = () => {
  const {address, ports} = vpnData.ingress;
  downloadJson("paqet-game-ingress.json", {format:"paqet-game-entry-v1", address, ports});
};
$("#vpn-disconnect").onclick = async () => {
  if (await confirmAction("فورواردهایی که پنل برای VPN روی این تونل ساخته حذف شوند؟", {ok:"جدا کردن", danger:true})) {
    await runVPNAction({action:"disconnect"}, "ورودی جدا شد.");
  }
};

$("#vpn-stop-gateway").onclick = async () => {
  if (await confirmAction("سرویس‌های VPN خارج متوقف شوند؟ پروفایل‌ها برای فعال‌سازی بعدی ذخیره می‌مانند.", {ok:"توقف", danger:true})) {
    await runVPNAction({action:"gateway-stop"}, "گیرنده متوقف شد.");
  }
};

function populateGameOptions(groups, games) {
  const selector = vpnClientForm.elements.game;
  for (const [id, name] of groups) {
    const group = document.createElement("optgroup");
    group.label = name;
    for (const game of games.filter(game => game.group === id)) {
      group.append(new Option(game.title, game.id));
    }
    selector.append(group);
  }
}

function openGameProfile(game) {
  selectPanelView($("#game-vpn"), "clients");
  $("#vpn-client-editor").open = true;
  vpnClientForm.elements.game.value = game?.id || "";
  vpnClientForm.elements.routing.value = "auto";
  vpnClientForm.elements.label.value = "";
  vpnClientForm.elements.label.required = !game;
  vpnClientForm.elements.label.placeholder = game?.title || "رایانهٔ بازی";
  syncVPNRouting();
  vpnClientForm.elements.game.focus();
}

export { configureGameVPN, loadGameVPN, openGameProfile, populateGameOptions };
