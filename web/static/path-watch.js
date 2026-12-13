import { $, api, confirmAction, digits, downloadJson, showError } from "./ui.js";

const labels = {
  ok:"همتا پاسخ می‌دهد", weak:"افت کیفیت", down:"بدون پاسخ KCP", failed:"خرابی سرویس",
  stopped:"توقف سرویس", unknown:"آزمون ناموفق", missing:"کلاینت در دسترس نیست",
  stale:"نمونه قدیمی است", waiting:"منتظر اولین نمونه", off:"پایش خاموش"
};
const signals = {mtu:"اندازهٔ بسته", timeout:"پایان مهلت", reset:"قطع ارتباط", refused:"رد اتصال",
  socket_failure:"خطای سوکت", restart:"راه‌اندازی دوباره", resource:"کمبود منابع"};
const commands = {start:"شروع",stop:"توقف",restart:"راه‌اندازی مجدد",enable:"اجرای خودکار",
  disable:"لغو اجرای خودکار",config:"ویرایش فایل",tune:"تنظیمات KCP",forwards:"انتقال پورت",
  network:"شبکه",stability:"پروفایل پایداری",action:"فرمان سرویس"};
const results = {running:"در حال اجرا",done:"انجام شد",error:"ناموفق"};
const clock = seconds => new Date(seconds*1000).toLocaleTimeString("fa-IR");
const fmt = (n,unit="") => n==null ? "—" : digits.format(Math.round(n*10)/10)+unit;
const picker = $("#path-picker");
let data, openDetails, busy=false;
function item(text) {
  const li=document.createElement("li");
  li.textContent=text;
  return li;
}
function render() {
  const name=picker.value;
  const rec=data.watches[name];
  const state=rec?.state||"off";
  const point=rec?.last||{};
  const history=rec?.history||[];
  const valid=state!=="stale";
  const available=data.core_probe && data.tunnels.some(r=>r.name===name&&r.tunable);
  $("#path-board").dataset.state=state;
  $("#path-caption").textContent=(data.demo?"دادهٔ نمایشی · ":"")+fmt(Object.keys(data.watches).length)+" کلاینت تحت پایش از ۶ ظرفیت";
  $("#path-state").textContent=labels[state];
  $("#path-grade").textContent=fmt(valid?point.score:null);
  $("#path-ms").textContent=fmt(valid?point.ms:null," ms");
  $("#path-jitter").textContent=fmt(valid?point.jitter:null," ms");
  $("#path-loss").textContent=fmt(valid?rec?.loss:null,"٪");
  $("#path-toggle").textContent=rec?"توقف و پاک‌کردن پایش":"شروع پایش";
  $("#path-toggle").disabled=busy||!rec&&!available;
  $("#path-export").hidden=$("#path-repair").hidden=$("#path-events").hidden=!rec;
  $("#path-detail").hidden=!data.tunnels.some(t=>t.name===name);
  $("#path-auto").checked=!!rec?.auto;
  $("#path-auto").disabled=busy;
  picker.disabled=busy||!name;
  $("#path-trend").hidden=!history.length;
  if(history.length){
    $("#path-span").textContent=fmt(history.length)+" نوبت اخیر · از "+clock(history[0].at);
    $("#path-time").textContent="آخرین نمونه "+clock(point.at);
    $("#path-bands").replaceChildren(...history.map(p=>{
      const bar=document.createElement("i");
      bar.dataset.state=p.state;
      bar.title=clock(p.at)+" · "+labels[p.state]+" · "+fmt(p.score);
      bar.setAttribute("aria-label",bar.title);
      bar.setAttribute("role","img");
      return bar;
    }));
  }
  const hints=[];
  if(!name)hints.push("پایش KCP از پنل سمت کلاینت و با فایل مستقل تونل انجام می‌شود.");
  else if(!data.core_probe)hints.push("ابزار paqet-health نصب نیست. نصب هستهٔ آزمون را بررسی کنید.");
  else if(!rec)hints.push("برای ثبت کیفیت مسیر حتی وقتی پنل بسته است، پایش را شروع کنید. هر دقیقه ۵ پاسخ از همتا بررسی می‌شود.");
  else if(state==="unknown")hints.push("اجرای آزمون ممکن نشد. تنظیمات کلاینت و ابزار آزمون هسته را بررسی کنید.");
  else if(state==="down")hints.push("هیچ‌یک از ۵ درخواست پاسخ نگرفت. مسیر شبکه و سرویس سمت مقابل را بررسی کنید.");
  else if(state==="failed")hints.push("سرویس محلی از کار افتاده است. لاگ زنده را بررسی کنید.");
  if(valid && (point.drops||point.errors))hints.push("رابط مشترک میزبان · "+fmt(point.drops)+" بستهٔ حذف‌شده و "+fmt(point.errors)+" خطا از نوبت قبل. این شمارنده مختص تونل نیست.");
  if(valid && point.signals?.length)hints.push("نشانه‌های لاگ اخیر · "+point.signals.map(k=>signals[k]).join("، "));
  if(rec?.hint==="mtu")hints.push("در آزمون‌های تونل، اندازهٔ مجاز بسته را بررسی کنید.");
  if(rec?.hint==="resilient")hints.push("به دلیل پاسخ‌های ازدست‌رفته یا نوسان بالا، پیش‌نمایش پروفایل پایداری را بررسی کنید.");
  if(rec?.auto && rec.next_attempt>Date.now()/1000)hints.push("محدودیت بازیابی تا "+clock(rec.next_attempt));
  $("#path-advice").textContent=hints.join(" ");
  $("#path-advice").hidden=!hints.length;
  const events=(rec?.events||[]).slice().reverse().map(e=>{
    const start=new Date(e.start*1000).toLocaleString("fa-IR");
    const duration=e.end?"بازگشت پاسخ پس از "+fmt(e.end-e.start)+" ثانیه":e.interrupted?"پایش قطع شد":"بازگشت پاسخ ثبت نشده";
    return item(start+" · "+labels[e.state]+" · "+duration);
  });
  for(const p of history.filter(p=>p.recovery))events.push(item(clock(p.at)+" · تلاش برای بازیابی · "+({failed:"ناموفق",started:"شروع سرویس تأیید شد",requested:"درخواست ثبت شد"})[p.recovery]));
  $("#path-event-list").replaceChildren(...(events.length?events:[item("اختلالی ثبت نشده است.")]));
}
export function paintWatch(overview, details){
  data=overview;
  openDetails=details;
  const names=[...new Set([...Object.keys(data.watches),...data.tunnels.filter(t=>t.role==="client"&&t.tunable).map(t=>t.name)])];
  const prev=picker.value;
  const options=names.map(n=>new Option(n+(data.watches[n]?" •":""),n));
  if(!options.length)options.push(new Option("بدون کلاینت",""));
  if(options.length!==picker.length||options.some((o,i)=>o.text!==picker.options[i].text)){
    picker.replaceChildren(...options);
    if(names.includes(prev))picker.value=prev;
  }
  const jobs=data.jobs||[];
  $("#recent-operations").hidden=!jobs.length;
  $("#recent-title").textContent="عملیات اخیر تونل‌ها · "+fmt(jobs.length);
  $("#recent-list").replaceChildren(...jobs.map(j=>item([clock(j.at),j.name,commands[j.operation],results[j.status]].join(" · "))));
  render();
}
async function change(action,enabled){
  const name=picker.value;
  if(!name||busy)return;
  busy=true;
  const context=data;
  showError("#path-error");
  try{
    render();
    if(action==="disable"&&!await confirmAction("پایش متوقف و سوابق این کلاینت پاک شود؟ ابتدا می‌توانید گزارش بگیرید.",{danger:true}))return;
    if(enabled&&!await confirmAction("فقط سرویس دارای اجرای خودکار پس از سه نوبت خرابی و سابقهٔ پاسخ سالم شروع می‌شود. حداقل فاصلهٔ تلاش‌ها ۳۰ دقیقه است. سرویس متوقف را روشن نمی‌کنیم."))return;
    const watches=await api("path-watch",{action,name,enabled});
    if(data){data.watches=watches;paintWatch(data,openDetails);}
  }catch(e){if(context===data||picker.value===name)showError("#path-error",e.message);}
  finally{busy=false;if(data)render();}
}
picker.onchange=()=>{showError("#path-error");render();};
$("#path-auto").onchange=e=>change("recovery",e.target.checked);
$("#path-toggle").onclick=()=>change(data.watches[picker.value]?"disable":"enable");
$("#path-detail").onclick=()=>openDetails(picker.value);
$("#path-export").onclick=async()=>{
  try{downloadJson("paqet-watch.json",await api("tunnels/"+picker.value+"/watch-report"));}
  catch(e){showError("#path-error",e.message);}
};
document.addEventListener("paqet-session-ended",()=>{data=null;picker.replaceChildren();});
