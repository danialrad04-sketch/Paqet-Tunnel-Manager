import {$, api, confirmAction, digits, showError, toast} from "./ui.js";

const dialog = $("#resume-dialog"), form = $("#resume-form"), invite = $("#rs-invite");
const field = name => form.elements.namedItem(name);
let state, editing, sequence = 0, pending = false;
const reasons = {
  budget:"مهلت بازیابی تمام شد", pair:"کد اتصال یا نسخه پذیرفته نشد", lost:"نشست در خروجی پیدا نشد",
  capacity:"ظرفیت تکمیل یا پذیرش متوقف شده", target:"مقصد محلی پاسخ نداد", policy:"سیاست تازه معتبر نیست",
  handover:"تحویل به نسخهٔ تازه انجام نشد", transport:"مسیر در دسترس نیست"
};
function node(tag, value, cls="") {
  const item = document.createElement(tag);
  item.textContent = value;
  item.className = cls;
  return item;
}
function metric(title, value) {
  const box = node("div", "", "card");
  box.append(node("span",title,"muted"),node("strong",value));
  return box;
}
function card(item) {
  const status = item.status;
  const entry = item.Role === "entry";
  const article = node("article","","card rs-item");
  const head = node("div","","rs-head");
  const badge = state.demo ? "نمایشی" : !status ? "بدون گزارش تازه" : item.policy.Drain ? "در حال تخلیه" :
    !status.paired ? "منتظر جفت‌سازی" : "در حال اجرا";
  head.append(node("h2",item.Name),node("span",badge,status ? "rs-live" : "muted"));
  article.append(head,node("p",(entry ? "ورودی ایران" : "خروجی خارج")+" · "+item.Mode.toUpperCase()+" · پورت محلی "+digits.format(item.Listen).replaceAll("٬","")+
    " · "+(entry ? "گیرنده" : "مقصد")+" "+item.Target,"muted"));
  if (item.pending_upgrade) article.append(node("p","نسخهٔ جدید نصب شده است. این پردازش تا تحویل زنده یا راه‌اندازی بعدی با نسخهٔ قبلی کار می‌کند.","rs-note"));
  if (status) {
    article.append(node("p",digits.format(status.live)+" نشست · "+digits.format(status.recovered)+" بازیابی · "+
      digits.format(Math.round(status.memory/1024))+" KiB در صف"+(item.Mode==="udp" ? " · "+digits.format(status.expired)+" حذف بسته" : "")));
    if (status.error) article.append(node("p",reasons[status.error] || "خطا در نشست اخیر","error"));
  }
  for (const [i,path] of item.Paths.entries()) {
    const route = status?.paths?.[i];
    const row = node("div","","rs-line");
    row.append(node("bdi",path.Tunnel || "127.0.0.1:"+path.Port));
    if (route) row.append(node("span", (route.cooling ? "در انتظار بازیابی" : route.warm ? "آماده‌به‌کار" : "فعالیت "+digits.format(route.load))+
      " · "+digits.format(route.ms)+" ms · "+digits.format(route.failures)+" وقفه · "+digits.format(Math.round(route.bps/125000))+" Mbps"));
    article.append(row);
  }
  if (item.Paths.length>1 && item.Paths[0].Domain && item.Paths[0].Domain===item.Paths[1].Domain)
    article.append(node("p","هر دو مسیر از رابط و دروازهٔ یکسان استفاده می‌کنند.","muted"));
  const actions = node("div","","inventory-actions");
  function button(action,label) {
    const b=node("button",label,"btn outline sm");
    b.dataset.resumeAction=item.Name+"-"+action;
    b.onclick=async()=>{
      if(action==="policy"){open(item);return;}
      if(action==="stop" && !await confirmAction("سرویس متوقف و نشست‌های آن قطع شوند؟",{ok:"توقف",danger:true}))return;
      if(action==="upgrade" && !await confirmAction("نسخهٔ نصب‌شده برای اتصال‌های جدید اجرا شود؟ نشست‌های جاری در پردازش قبلی می‌مانند."))return;
      b.disabled=true;
      try{
        const result=await api("resume",{name:item.Name,action});
        if(result.code){$("#rs-code").value=result.code;invite.showModal();return;}
        toast("درخواست ثبت شد");
        await loadResume();
      }catch(e){showError("#resume-error",e.message);}
      finally{b.disabled=false;}
    };
    actions.append(b);
  }
  button("policy","تنظیم ظرفیت");
  if (!state.demo) {
    if (!entry && status && !status.paired) button("invite","کد اتصال");
    if (entry && item.Mode==="tcp" && status) button("upgrade","تحویل زنده");
    button(status ? "stop" : "start",status ? "توقف" : "راه‌اندازی");
  }
  article.append(actions);
  return article;
}
export async function loadResume() {
  const current=++sequence;
  try {
    const data=await api("resume");
    if (current!==sequence || $("#workspace").hidden) return;
    state=data;
    $("#resume-add").disabled=!state.available;
    $("#resume-error").classList.toggle("rs-demo",!!state.demo);
    showError("#resume-error",!state.available ? "برای نصب یا تعمیر موتور، در بخش به‌روزرسانی پنل «بررسی و نصب به‌روزرسانی» را بزنید." :
      state.demo ? "حالت نمایشی است. سرویس واقعی اجرا نمی‌شود." : "");
    const total = key => digits.format(data.items.reduce((sum,row)=>sum+(row.status?.[key]||0),0));
    $("#resume-summary").replaceChildren(metric("تونل‌های ثبت‌شده",digits.format(data.items.length)),
      metric("نشست‌های جاری",total("live")),metric("بازیابی موفق",total("recovered")),metric("بستهٔ حذف‌شده",total("expired")));
    const focused = document.activeElement?.dataset.resumeAction;
    $("#resume-cards").replaceChildren(...data.items.map(card));
    if(focused) document.querySelector('[data-resume-action="'+CSS.escape(focused)+'"]')?.focus({preventScroll:true});
    $("#resume-intro").hidden=!!data.items.length;
  } catch(e){if(current===sequence)showError("#resume-error",e.message);}
}
function toggle(id,visible) {
  const box=$(id);box.hidden=!visible;
  if (box.tagName==="FIELDSET") box.disabled=!visible;
  else for(const child of box.querySelectorAll("input"))child.disabled=!visible;
}
function sync() {
  const entry=field("role").value==="entry",auto=field("source").value==="auto";
  toggle("#rs-base",!editing);toggle("#rs-target",!entry);toggle("#rs-entry",entry);
  toggle("#rs-auto",auto);toggle("#rs-manual",!auto);
  toggle("#rs-warm",entry);toggle("#rs-ttl",field("mode").value==="udp");toggle("#rs-drain",!!editing);
  $("#rs-preview").textContent=editing ? "تغییرات ظرفیت در حین کار اعمال می‌شوند. کاهش سقف نشست، اتصال‌های جاری را قطع نمی‌کند." :
    entry ? "برنامهٔ ایران به 127.0.0.1:"+field("listen").value+" متصل می‌شود. از مسیرهای منتهی به همان خروجی استفاده کنید." :
    "خروجی فقط روی همین میزبان گوش می‌دهد. پس از ساخت، کد اتصال ایران را دریافت می‌کنید.";
}
function open(item=null) {
  if(!state)return;
  editing=item;form.reset();showError("#rs-form-error","");
  for(const name of ["primary","backup"]){
    field(name).replaceChildren(new Option(name==="primary" ? "انتخاب تونل" : "بدون پشتیبان",""),
      ...state.clients.map(s=>new Option(s,s)));
  }
  if(!state.clients.length)field("source").value="manual";
  if(item){
    field("role").value=item.Role;field("mode").value=item.Mode;
    for(const [key,value] of Object.entries(item.policy)) {
      if(typeof value==="boolean")field(key).checked=value;else field(key).value=value;
    }
  }
  $("#rs-limits").open=!!editing;
  $("#resume-title").textContent=item ? "ظرفیت و بازیابی · "+item.Name : "تونل جدید";
  $("#rs-submit").textContent=item ? "اعمال تغییرات" : "ساخت و راه‌اندازی";
  sync();dialog.showModal();
}
form.oninput=sync;
form.addEventListener("invalid",event=>{
  if($("#rs-limits").contains(event.target)) $("#rs-limits").open=true;
},true);
field("role").onchange=()=>{field("listen").value=field("role").value==="entry"?"18080":"19443";sync();};
form.onsubmit=async e=>{
  e.preventDefault();
  if(pending)return;
  const payload=Object.fromEntries(new FormData(form));
  payload.Warm=field("Warm").checked;payload.Drain=field("Drain").checked;
  payload.action=editing ? "policy":"create";
  if(editing)payload.name=editing.Name;
  if(payload.primary){
    if(!await confirmAction("اگر فوروارد محلی آماده نباشد، تونل انتخابی برای اعمال تغییرات دوباره راه‌اندازی می‌شود. ادامه می‌دهید؟"))return;
    payload.confirm=true;
  }
  pending=true;$("#rs-submit").disabled=true;
  try{
    const result=await api("resume",payload);
    dialog.close();
    if(result.code){$("#rs-code").value=result.code;invite.showModal();}
    else toast(state.demo ? "در پیش‌نمایش ذخیره شد" : "تنظیمات ذخیره شد");
    await loadResume();
  }catch(e){showError("#rs-form-error",e.message);}
  finally{pending=false;$("#rs-submit").disabled=false;}
};
$("#resume-add").onclick=()=>open();
$("#resume-refresh").onclick=loadResume;
$("#rs-copy").onclick=async()=>{
  $("#rs-code").select();
  try{await navigator.clipboard.writeText($("#rs-code").value);$("#rs-copy").textContent="کپی شد";}
  catch{$("#rs-copy").textContent="کد را دستی کپی کنید";}
};
invite.onclose=()=>{$("#rs-code").value="";$("#rs-copy").textContent="کپی کد اتصال";};
dialog.onclose=()=>{field("code").value="";};
document.addEventListener("paqet-session-ended",()=>{
  sequence++;state=null;dialog.close();invite.close();$("#resume-cards").replaceChildren();
});
setInterval(()=>{
  if(!document.hidden&&!$("#workspace").hidden&&!$("#resume").hidden&&!document.querySelector("dialog[open]")&&!pending)loadResume();
},10000);
