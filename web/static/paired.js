import { $, api, confirmAction, showError, toast, downloadJson, downloadFile, listButton } from "./ui.js";

const fields = {name:"نام تونل",status:"وضعیت",port:"پورت",mode:"حالت",mtu:"MTU",block:"رمزنگاری",data:"FEC داده",parity:"FEC افزونه"};
const invite=$("#pair-invite"), join=$("#pair-join"), trial=$("#pair-trial");
let current=null, busy=false, timer, generation=0;
function clearCode(){
  $("#pair-code").value="";
  $("#pair-code-box").hidden=true;
  clearTimeout(timer);
}
document.addEventListener("paqet-session-ended",()=>{
  generation++;
  current=null;
  clearCode();
  invite.reset();
  join.reset();
  $("#backup-plan").reset();
  $("#backup-unlock").reset();
  $("#backup-list").replaceChildren();
  $("#pair-connected").hidden=true;
});
export function pairOptions(rows){
  for(const [form,role] of [[invite,"server"],[join,"client"],[$("#backup-plan"),"backup"]]){
    const select=form.elements.name;
    const names=rows.filter(t=>role==="backup"?t.editable:t.role===role&&t.tunable).map(t=>t.name);
    if(select.length===names.length && names.every((n,i)=>select.options[i].value===n))continue;
    const previous=select.value;
    select.replaceChildren(...names.map(name=>new Option(name,name)));
    if(names.includes(previous))select.value=previous;
  }
}
function draw(view){
  current=view;
  const connected=!!view.side, receiver=view.side==="server";
  $("#pair-setup").hidden=connected||view.error;
  $("#pair-connected").hidden=!connected;
  $("#pair-revoke").hidden=(!connected&&!view.invite_until)||view.pending;
  $("#pair-status").textContent=view.error?"فایل وضعیت جفت‌سازی نیاز به بررسی دارد.":connected?
    [view.name,receiver?"پنل دریافت‌کننده":"پنل مدیریت",view.write?"دسترسی محدود KCP":"فقط خواندنی"].join(" · "):
    view.invite_until>Date.now()/1000?"دعوت صادر شده است.":"یک تونل از هر سمت را انتخاب کنید.";
  if(connected||!view.invite_until)clearCode();
  $("#pair-summary").hidden=!view.remote;
  $("#pair-diff").textContent="";
  trial.hidden=!view.remote||!view.write||view.pending||view.peer?.pending;
  $("#pair-commit").hidden=!view.pending||receiver||!!view.decision||!!view.problem||!view.remote;
  $("#pair-undo").hidden=!view.pending||!!view.decision;
  $("#pair-release").hidden=!(view.pending&&(view.problem||view.decision));
  const outcomes={saved:"آخرین آزمایش ثبت شد.",restored:"تنظیمات قبلی بازیابی شد.",manual:"پیگیری دستی پایان یافت."};
  $("#pair-note").textContent=view.problem?"فایل تغییر کرده و بازگشت متوقف شده است. هر دو فایل را دستی بررسی کنید.":
    view.decision?"پاسخ ثبت نهایی قطعی نیست. پنل در حال پیگیری است. تا تأیید هر دو سمت تغییر دیگری ندهید.":
    view.pending?"آزمایش باز است. زمان بازگشت محلی "+new Date(view.until*1000).toLocaleTimeString("fa-IR"):
    view.peer?.pending?"آزمایشی روی همتا باز است. در پنل سرور وضعیت را بررسی کنید.":outcomes[view.last?.outcome]||"";
  $("#pair-history").hidden=!view.history?.length;
  $("#pair-log").replaceChildren(...(view.history||[]).slice().reverse().map(event=>{
    const li=document.createElement("li");
    li.textContent=[when(event.at),event.mode,event.mtu,({saved:"ثبت شد",restored:"بازگشت",manual:"پایان دستی"})[event.outcome]].filter(Boolean).join(" · ");
    return li;
  }));
  if(!view.remote)return;
  const differences=Object.keys(fields).filter(k=>!["name","status"].includes(k)&&view.local[k]!==view.remote[k]);
  for(const side of ["local","remote"]){
    const target=$("#pair-"+side);
    target.replaceChildren();
    for(const [key,label] of Object.entries(fields)){
      const term=document.createElement("dt"),value=document.createElement("dd");
      term.textContent=label;
      value.textContent=({active:"فعال",inactive:"متوقف",failed:"ناموفق"})[key==="status"?view[side][key]:""]||view[side][key] || (["data","parity"].includes(key)?"0":"پیش‌فرض");
      value.classList.toggle("different",differences.includes(key));
      target.append(term,value);
    }
  }
  $("#pair-diff").textContent=differences.length?"اختلاف تنظیمات · "+differences.map(k=>fields[k]).join("، "):
    "پارامترهای عمومی یکسان‌اند. کلید و آدرس بین پنل‌ها ارسال نمی‌شود.";
  if(!trial.hidden){
    trial.elements.mode.value=view.local.mode||"fast";
    if(!trial.elements.mode.value)trial.elements.mode.value="fast";
    trial.elements.mtu.value=Math.min(Number(view.local.mtu)||1350,Number(view.remote.mtu)||1350,1450);
  }
}
async function run(payload){
  if(busy)return;
  const session=generation;
  busy=true;
  showError("#pair-error");
  $("#servers-paired").querySelectorAll("button").forEach(b=>b.disabled=true);
  $("#pair-status").textContent="در حال بررسی وضعیت…";
  try{
    let view=await api("paired",payload);
    if(session!==generation)return;
    draw(view);
    if(view.code){
      $("#pair-code-box").hidden=false;
      $("#pair-code").value=view.code;
      timer=setTimeout(clearCode,300000);
      delete view.code;
    }
    if(view.side==="client"){
      view=await api("paired",{action:"read"});
      if(session===generation)draw(view);
    }
    if(payload)toast("وضعیت مدیریت دو سمت به‌روز شد.");
  }catch(error){
    if(session!==generation)return;
    try{const local=await api("paired");if(session===generation)draw(local);}
    catch{ $("#pair-status").textContent="وضعیت نامشخص است. دوباره بررسی کنید.";trial.hidden=true; }
    showError("#pair-error",error.message);
  }finally{
    busy=false;
    $("#servers-paired").querySelectorAll("button").forEach(b=>b.disabled=false);
  }
}
export function loadPair(rows){pairOptions(rows);return run();}
$("#pair-refresh").onclick=()=>run();
$("#pair-code").onclick=e=>e.target.select();
invite.onsubmit=e=>{
  e.preventDefault();
  clearCode();
  run({action:"invite",name:invite.elements.name.value,write:invite.elements.write.checked});
};
join.onsubmit=e=>{
  e.preventDefault();
  const data=Object.fromEntries(new FormData(join));
  join.elements.code.value="";
  run({action:"join",...data});
};
trial.onsubmit=async e=>{
  e.preventDefault();
  const view=current;
  if(!view?.remote||busy)return;
  const values=Object.fromEntries(new FormData(trial));
  const before=r=>(r.mode||"پیش‌فرض")+" / "+(r.mtu||"پیش‌فرض");
  if(await confirmAction("کلاینت "+before(view.local)+" و سرور "+before(view.remote)+" به "+before(values)+" تغییر کنند؟ راه‌اندازی دوباره باعث وقفه می‌شود. برای حفظ تغییرات حتماً ثبت نهایی را بزنید.",{ok:"شروع آزمایش"})){
    await run({action:"trial",local:view.local.rev,remote:view.remote.rev,...values});
  }
};
for(const [action,message] of Object.entries({
  commit:"در صورت دریافت حداقل چهار پاسخ از پنج درخواست، تنظیمات روی دو سمت ثبت شود؟",
  undo:"تنظیمات پیش از آزمایش بازیابی شود؟ از پنل سرور فقط همان سمت بازیابی می‌شود.",
  revoke:"مجوز محلی حذف شود؟ روی پنل سرور هم مجوز را لغو کنید.",
  release:"آیا وضعیت هر دو سمت را دستی بررسی کردید؟ این کار پیگیری و نقطهٔ بازگشت آزمایش محلی را حذف می‌کند و فایل را تغییر نمی‌دهد."
})){
  $("#pair-"+action).onclick=async()=>{
    const tx=current?.tx;
    if(await confirmAction(message,{danger:action!=="commit"}))await run({action,tx});
  };
}

const plan=$("#backup-plan"), unlock=$("#backup-unlock");
const when=seconds=>new Date(seconds*1000).toLocaleString("fa-IR");
function renderBackups(data){
  const list=$("#backup-list");
  list.replaceChildren();
  if(data.blocked)showError("#backup-error","فایل زمان‌بندی نیاز به بررسی دارد.");
  for(const [name,row] of Object.entries(data.rows)){
    const card=document.createElement("section");
    const title=document.createElement("h3");
    title.textContent=name;
    const note=document.createElement("p");
    note.textContent=row.error?"ثبت خودکار ناموفق بود. فایل تونل و فضای دیسک را بررسی کنید.":row.hours?
      "هر "+row.hours+" ساعت · نوبت بعد "+when(row.due):"زمان‌بندی متوقف است.";
    card.append(title,note);
    if(row.files.length){
      const select=document.createElement("select");
      select.className="select";
      select.setAttribute("aria-label","انتخاب نسخهٔ "+name);
      for(const file of row.files)select.add(new Option(when(Number(file.split("-")[0])),file));
      card.append(select);
      listButton(card,"دریافت نسخهٔ رمزگذاری‌شده",()=>loadBackups({action:"download",name,file:select.value}));
    }
    if(row.hours){
      listButton(card,"پشتیبان‌گیری اکنون",()=>loadBackups({name,action:"now"}));
      listButton(card,"توقف زمان‌بندی",async()=>{
        if(await confirmAction("ثبت خودکار "+name+" متوقف شود؟ نسخه‌های موجود حفظ می‌شوند."))await loadBackups({name,action:"disable"});
      });
    }
    list.append(card);
  }
}
export async function loadBackups(payload){
  const session=generation;
  showError("#backup-error");
  try{
    const response=await api("scheduled",payload);
    if(session!==generation)return;
    if(payload?.action==="download")downloadJson("paqet-"+payload.file,response);
    else if(payload?.action==="unlock")downloadFile("paqet-recovered.yaml",response.yaml,"text/plain");
    else renderBackups(response);
  }catch(e){if(session===generation)showError("#backup-error",e.message);}
}
$("#backup-reload").onclick=()=>loadBackups();
plan.onsubmit=async e=>{
  e.preventDefault();
  const values=Object.fromEntries(new FormData(plan));
  plan.elements.password.value=plan.elements.repeat.value="";
  if(values.password!==values.repeat)return showError("#backup-error","عبارت‌ها یکسان نیستند.");
  delete values.repeat;
  const button=plan.querySelector("button");
  button.disabled=true;
  try{await loadBackups({action:"enable",...values});}
  finally{button.disabled=false;}
};
unlock.onsubmit=async e=>{
  e.preventDefault();
  const file=unlock.elements.bundle.files[0],password=unlock.elements.password.value;
  unlock.elements.password.value="";
  if(!file||file.size>400000)return showError("#backup-error","اندازهٔ فایل معتبر نیست.");
  const button=unlock.querySelector("button");
  button.disabled=true;
  try{await loadBackups({action:"unlock",bundle:JSON.parse(await file.text()),password});}
  catch{showError("#backup-error","فایل JSON معتبر نیست.");}
  finally{button.disabled=false;}
};
