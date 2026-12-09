const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();
const initData = tg?.initData || "";
const $ = (id) => document.getElementById(id);
let me = null;
const titles = {home:"Главная",profile:"Профиль",inventory:"Инвентарь",pets:"Питомцы",shop:"Магазин",market:"Рынок",quests:"Задания",friends:"Друзья",settings:"Настройки",admin:"Статистика"};

function notice(message, kind="error") {
  const node = $("notice");
  node.hidden = false;
  node.dataset.kind = kind;
  node.textContent = message;
}
function loading(message="Загружаем данные…") {
  $("content").innerHTML = '<article class="stat-card"><strong>'+esc(message)+'</strong><small>Подключаемся к единой экономике LDCoin.</small></article>';
}
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
async function api(path, options={}) {
  const headers = {"Accept":"application/json","Content-Type":"application/json","X-Telegram-Init-Data":initData,...(options.headers||{})};
  let response;
  try {
    response = await fetch("/api"+path, {...options, headers, cache:"no-store"});
  } catch (error) {
    throw new Error("Не удалось связаться с сервером LDCoin. Проверь подключение и попробуй ещё раз.");
  }
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; }
  catch { data = {detail:raw.slice(0,240) || "Сервер вернул пустой ответ"}; }
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data);
    throw new Error("API "+response.status+": "+(detail || "ошибка сервера"));
  }
  return data;
}
function card(title, body, sub="") {
  return '<article class="stat-card"><span>'+esc(title)+'</span><strong>'+esc(body)+'</strong><small>'+esc(sub)+'</small></article>';
}
function empty(message) { return '<article class="stat-card"><span>'+esc(message)+'</span></article>'; }

async function home() {
  loading();
  const m = await api("/me");
  me = m;
  const jobs = await api("/jobs");
  $("content").innerHTML =
    '<div class="welcome"><div><div class="eyebrow light">ТВОЁ ПРОСТРАНСТВО</div><h2 id="hello"></h2><p>Твоя игровая экономика — в одном месте.</p></div><div class="coin-art">Ł</div></div>'+
    '<div class="stats-grid">'+
      '<article class="stat-card balance"><span>Баланс</span><strong>'+Number(m.balance).toLocaleString("ru-RU")+'</strong><small>LD Coin</small></article>'+
      '<article class="stat-card"><span>Уровень</span><strong>'+esc(m.level)+'</strong><small>'+Number(m.xp).toLocaleString("ru-RU")+' XP</small></article>'+
      '<article class="stat-card"><span>Питомцы</span><strong>'+esc(m.pets)+'</strong><small>'+esc(m.active_pets)+' активных</small></article>'+
    '</div>'+
    '<div class="section-head"><div><div class="eyebrow">ПРОФЕССИЯ</div><h2>Работа</h2></div></div>'+
    '<div class="actions"><select id="job-select" class="action">'+jobs.map(j=>'<option value="'+esc(j.key)+'" '+(j.key===m.job?'selected':'')+'>'+esc(j.name)+' — '+Number(j.salary).toLocaleString("ru-RU")+' LD / '+esc(j.cooldown)+' ч</option>').join("")+'</select><button id="job-btn" class="action">Выбрать профессию</button></div>'+
    '<div class="section-head"><div><div class="eyebrow">БЫСТРЫЕ ДЕЙСТВИЯ</div><h2>Твой следующий шаг</h2></div></div>'+
    '<div class="actions"><button id="bank-btn" class="action primary">Получить награду банка <span>↗</span></button><button id="work-btn" class="action">Завершить смену <span>→</span></button></div>';
  $("hello").textContent = "Привет, "+(m.name || "пользователь")+"!";
  $("avatar").textContent = (m.name || "L").slice(0,1).toUpperCase();
  if (m.is_owner && !$("admin-nav")) {
    const nav = document.createElement("button");
    nav.id = "admin-nav"; nav.className = "nav"; nav.dataset.section = "admin";
    nav.innerHTML = "▥ <span>Статистика</span>";
    $("navigation").append(nav);
  }
}
async function renderSection(section) {
  if (section === "home") return home();
  if (section === "profile") {
    const m = me || await api("/me");
    $("content").innerHTML =
      '<div class="stats-grid">'+card("Имя",m.name || "—","Публичный профиль")+card("Уровень",m.level,m.xp+" XP")+card("Баланс",Number(m.balance).toLocaleString("ru-RU"),"LD Coin")+'</div>'+
      '<div class="section-head"><div><div class="eyebrow">ПЕРЕВОД</div><h2>Отправить LD Coin</h2></div></div>'+
      '<form id="transfer-form" class="actions"><input id="recipient" type="number" min="1" placeholder="Telegram ID получателя" required><input id="amount" type="number" min="1" max="200000" placeholder="Сумма" required><button class="action primary" type="submit">Перевести <span>↗</span></button></form>';
    $("transfer-form").addEventListener("submit", async e => {
      e.preventDefault();
      try {
        const r = await api("/transfers",{method:"POST",body:JSON.stringify({recipient_telegram_id:Number($("recipient").value),amount:Number($("amount").value)})});
        notice("Перевод выполнен. Остаток: "+Number(r.balance).toLocaleString("ru-RU")+" LD","success");
        await home();
      } catch (error) { notice(error.message); }
    });
    return;
  }
  const endpoints = {inventory:"/inventory",pets:"/pets",shop:"/shop",market:"/market",quests:"/quests",friends:"/friends"};
  if (endpoints[section]) {
    const rows = await api(endpoints[section]);
    const labels = {inventory:["name","quantity"],pets:["name","rarity"],shop:["name","price"],market:["title","unit_price"],quests:["title","description"],friends:["status","requester_id"]};
    const [main,secondary] = labels[section];
    $("content").innerHTML = '<div class="section-head"><div><div class="eyebrow">L D C O I N</div><h2>'+esc(titles[section])+'</h2></div></div><div class="stats-grid">'+(rows.length ? rows.map(x=>card(x[main] ?? "—",x[secondary] ?? "",section==="pets"?(x.active?"Активен":"Не активен"):"")).join("") : empty("Здесь пока пусто."))+'</div>';
    return;
  }
  if (section === "settings") {
    $("content").innerHTML = '<div class="section-head"><div><div class="eyebrow">ПРИЛОЖЕНИЕ</div><h2>Настройки</h2></div></div><article class="stat-card"><span>Тема интерфейса</span><strong>Системная</strong><small>Настройка темы профиля будет подключена к сохранённым настройкам аккаунта.</small></article><article class="stat-card"><span>Авторизация</span><strong>Telegram Web App</strong><small>Данные аккаунта передаются через подпись Telegram.</small></article>';
    return;
  }
  if (section === "admin") return showAdmin();
}
async function openSection(section) {
  $("page-title").textContent = titles[section] || "LDCoin";
  $("notice").hidden = true;
  loading("Открываем раздел «"+(titles[section] || section)+"»…");
  try {
    await renderSection(section);
    document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x.dataset.section===section));
  } catch (error) {
    $("content").innerHTML = '<article class="stat-card"><strong>Не удалось загрузить раздел</strong><small>'+esc(error.message)+'</small><button id="retry-btn" class="action">Повторить</button></article>';
    notice(error.message);
    $("retry-btn")?.addEventListener("click",()=>openSection(section));
  }
}
async function showAdmin() {
  const s = await api("/admin/stats");
  const max = Math.max(1,...s.daily_events.map(x=>x.count));
  const bars = s.daily_events.map(x=>'<div class="bar-col"><div class="bar" style="height:'+Math.max(3,x.count/max*100)+'%"></div><small>'+esc(x.date.slice(5))+'</small></div>').join("");
  $("content").innerHTML = '<div class="stats-grid">'+card("Всего пользователей",s.total_users,"Зарегистрировано")+card("Активных за сутки",s.active_today,"Уникальные пользователи")+card("Действий за сутки",s.events_today,"События")+'</div><article class="stat-card chart-card"><span>Активность за 7 дней</span><div class="chart">'+bars+'</div></article>';
}
$("content").addEventListener("click",async e=>{
  const id = e.target.closest("button")?.id;
  if (!id) return;
  const actions = {
    "bank-btn": async()=>{const r=await api("/bank",{method:"POST"});notice("Банк начислил "+r.amount+" LD Coin.","success");await home();},
    "work-btn": async()=>{const r=await api("/work",{method:"POST"});notice("За смену начислено "+r.amount+" LD Coin.","success");await home();},
    "job-btn": async()=>{await api("/jobs/select",{method:"POST",body:JSON.stringify({job_key:$("job-select").value})});notice("Профессия выбрана.","success");await home();}
  };
  if (actions[id]) {
    const button = $(id); button.disabled = true;
    try { await actions[id](); }
    catch(error) { notice(error.message); }
    finally { if ($(id)) $(id).disabled = false; }
  }
});
$("navigation").addEventListener("click",e=>{
  const button = e.target.closest(".nav");
  if (button) openSection(button.dataset.section || "home");
});
async function load() {
  if (!initData) {
    $("content").innerHTML = '<article class="stat-card"><strong>Нужен запуск из Telegram</strong><small>Закрой это окно и открой Mini App кнопкой в личном чате с LDCoin bot.</small></article>';
    notice("Telegram не передал данные авторизации. Открой приложение из бота.");
    return;
  }
  await openSection("home");
}
load().catch(error=>notice(error.message));
