const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();
// Set this to the deployed FastAPI origin when the backend is hosted separately.
const API_BASE = (window.LDCOIN_API_URL || "").replace(/\/$/, "");
const $ = (id) => document.getElementById(id);
async function api(path, options={}) {
  const response = await fetch(API_BASE+"/api"+path, { ...options, headers: { "Content-Type":"application/json", "X-Telegram-Init-Data":initData, ...(options.headers||{}) }});
  const data = await response.json().catch(()=>({detail:"Не удалось прочитать ответ сервера"}));
  if (!response.ok) throw new Error(data.detail || "Ошибка запроса");
  return data;
}
const initData = tg?.initData || "";
function notice(text){$("notice").hidden=false;$("notice").textContent=text;}
async function showAdmin(){
  try{
    const s=await api("/admin/stats");
    const panel=$("admin-panel");panel.hidden=false;
    const max=Math.max(1,...s.daily_events.map(x=>x.count));
    const bars=s.daily_events.map(x=>'<div class="bar-col"><div class="bar" style="height:'+Math.max(3,x.count/max*100)+'%"></div><small>'+x.date.slice(5)+'</small></div>').join("");
    panel.innerHTML='<div class="section-head"><div><div class="eyebrow">OWNER ANALYTICS</div><h2>Использование LDCoin</h2></div></div><div class="stats-grid"><article class="stat-card"><span>Всего пользователей</span><strong>'+s.total_users+'</strong></article><article class="stat-card"><span>Активных за сутки</span><strong>'+s.active_today+'</strong></article><article class="stat-card"><span>Действий за сутки</span><strong>'+s.events_today+'</strong></article></div><article class="stat-card chart-card"><span>Активность за 7 дней</span><div class="chart">'+bars+'</div></article>';
    $("page-title").textContent="Статистика";
    panel.scrollIntoView({behavior:"smooth",block:"start"});
  }catch(e){notice(e.message);}
}
async function load(){
  if(!initData){notice("Открой Mini App через Telegram-бота, чтобы авторизоваться.");return;}
  try{
    const me=await api("/me");
    $("hello").textContent="Привет, "+(me.name||"пользователь")+"!";
    $("balance").textContent=Number(me.balance).toLocaleString("ru-RU");
    $("level").textContent=me.level;
    $("xp").textContent=Number(me.xp).toLocaleString("ru-RU")+" XP";
    $("pets").textContent=me.pets;
    $("active-pets").textContent=me.active_pets+" активных";
    $("avatar").textContent=(me.name||"L").slice(0,1).toUpperCase();
    if(me.is_owner && !$("admin-nav")){
      const nav=document.createElement("button");nav.id="admin-nav";nav.className="nav";nav.innerHTML="▥ <span>Статистика</span>";
      $("navigation").append(nav);nav.addEventListener("click",()=>{document.querySelectorAll(".nav").forEach(x=>x.classList.remove("active"));nav.classList.add("active");showAdmin();});
    }
  }catch(e){notice(e.message);}
}
$("bank-btn").addEventListener("click",async()=>{try{const r=await api("/bank",{method:"POST"});notice("Банк начислил "+r.amount+" LD Coin.");await load();}catch(e){notice(e.message);}});
$("work-btn").addEventListener("click",async()=>{try{const r=await api("/work",{method:"POST"});notice("За смену начислено "+r.amount+" LD Coin.");await load();}catch(e){notice(e.message);}});
document.querySelectorAll(".nav").forEach(btn=>btn.addEventListener("click",()=>{document.querySelectorAll(".nav").forEach(x=>x.classList.remove("active"));btn.classList.add("active");const title=btn.querySelector("span").textContent;$("page-title").textContent=title;if(btn.dataset.section!=="home")notice("Раздел «"+title+"» уже включён в структуру приложения; его рабочие сценарии будут расширяться следующими обновлениями.");else $("notice").hidden=true;}));
load();
