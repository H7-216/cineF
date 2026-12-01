// ---------- Traductions ----------
const I18N = {
  fr: { home:"Accueil", all:"Toutes les séries", search:"Rechercher une série…", watch:"▶ Regarder",
        episodes:"Épisodes", eps:"épisodes", continue:"Continuer à regarder", latest:"Ajoutées récemment",
        allcat:"Tout", empty:"Aucune série. Ajoute tes chaînes dans config.json.",
        noresult:"Aucun résultat.", ep:"Épisode", featured:"À LA UNE",
        demo:"Données de démonstration : lance l’action « Mise à jour du catalogue » dans l’onglet Actions du dépôt GitHub.",
        open:"Ouvrir sur la plateforme" },
  ar: { home:"الرئيسية", all:"كل المسلسلات", search:"ابحث عن مسلسل…", watch:"▶ شاهد الآن",
        episodes:"الحلقات", eps:"حلقة", continue:"تابع المشاهدة", latest:"أضيفت حديثاً",
        allcat:"الكل", empty:"لا توجد مسلسلات بعد.", noresult:"لا توجد نتائج.", ep:"الحلقة",
        featured:"مميز", demo:"بيانات تجريبية", open:"فتح على المنصة" },
};

// ---------- Stockage local (protégé) ----------
const store = {
  get(k, d){ try { return JSON.parse(localStorage.getItem(k)) ?? d } catch { return d } },
  set(k, v){ try { localStorage.setItem(k, JSON.stringify(v)) } catch {} },
};

let lang = store.get("lang", "ar");
let DATA = { series: [], categories: [] };
let activeCat = null;
let current = null;   // { s, index }
let openId = null;    // série affichée dans la fiche
const $ = s => document.querySelector(s);
const t = k => I18N[lang][k] || k;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));

// ---------- Historique ----------
const history = () => store.get("history", {});
const seen = () => store.get("seen", {});
function markWatched(s, i){
  const h = history(); h[s.id] = { index:i, at:Date.now() }; store.set("history", h);
  const sn = seen(); sn[s.id] = [...new Set([...(sn[s.id]||[]), s.episodes[i].id])]; store.set("seen", sn);
}

// ---------- Utilitaires ----------
function hue(str){ let h=0; for (const c of str) h = (h*31 + c.charCodeAt(0)) % 360; return h }
function posterHTML(src, title){
  const h = hue(title);
  const fb = `<div class="poster fallback" style="background:linear-gradient(135deg,hsl(${h} 60% 30%),hsl(${(h+60)%360} 60% 15%))">${esc(title)}</div>`;
  if (!src) return fb;
  return `<img class="poster" loading="lazy" src="${esc(src)}" alt="" onerror="this.outerHTML=this.nextElementSibling.innerHTML"><template>${fb}</template>`;
}
function embedURL(s, ep){
  return s.source === "dailymotion"
    ? `https://www.dailymotion.com/embed/video/${ep.id}?autoplay=1`
    : `https://www.youtube-nocookie.com/embed/${ep.id}?autoplay=1&rel=0&modestbranding=1`;
}
function watchURL(s, ep){
  return s.source === "dailymotion" ? `https://www.dailymotion.com/video/${ep.id}` : `https://www.youtube.com/watch?v=${ep.id}`;
}
const byId = id => DATA.series.find(s => s.id === id);

// ---------- Cartes ----------
function card(s){
  const h = history()[s.id];
  const pct = h ? Math.round(((h.index+1) / s.episodes.length) * 100) : 0;
  return `<div class="card" data-id="${esc(s.id)}">
    <div class="poster-wrap">${posterHTML(s.poster, s.title)}
      <span class="badge">${s.episodes.length} ${t("eps")}</span>
      ${pct ? `<div class="progress"><i style="width:${pct}%"></i></div>` : ""}
    </div>
    <div class="meta"><div class="t">${esc(s.title)}</div><div class="s">${esc(s.channel || "")}</div></div>
  </div>`;
}
function row(title, list, sub=""){
  if (!list.length) return "";
  return `<div class="row"><h2>${esc(title)} <small>${sub}</small></h2><div class="scroller">${list.map(card).join("")}</div></div>`;
}

// ---------- Accueil ----------
function renderHero(){
  const list = DATA.series;
  if (!list.length){ $("#hero").innerHTML = `<div class="hero-info"><p>${t("empty")}</p></div>`; return }
  const s = list[Math.floor(Math.random() * Math.min(list.length, 10))];
  $("#hero").innerHTML = `
    <div class="hero-bg" style="background:${s.poster ? `url('${esc(s.poster)}') center/cover` : `linear-gradient(135deg,hsl(${hue(s.title)} 55% 28%),#0b0b10)`}"></div>
    <div class="hero-info">
      <span class="tag">${t("featured")}</span>
      <h1>${esc(s.title)}</h1>
      <p>${esc(s.description || `${s.episodes.length} ${t("eps")} · ${s.channel || ""}`)}</p>
      <div class="btns">
        <button class="btn play" data-play="${esc(s.id)}">${t("watch")}</button>
        <button class="btn more" data-id="${esc(s.id)}">${t("episodes")}</button>
      </div>
    </div>`;
}
function renderRows(){
  const h = history();
  const cont = Object.entries(h).sort((a,b) => b[1].at - a[1].at).map(([id]) => byId(id)).filter(Boolean);
  const latest = [...DATA.series].sort((a,b) => (b.first_seen||"").localeCompare(a.first_seen||"")).slice(0, 20);
  let html = row(t("continue"), cont) + row(t("latest"), latest);
  for (const c of DATA.categories){
    const list = DATA.series.filter(s => (s.categories||[]).includes(c));
    html += row(c, list, `${list.length}`);
  }
  $("#rows").innerHTML = html;
}

// ---------- Toutes les séries ----------
function renderAll(){
  const q = $("#search").value.trim().toLowerCase();
  const cats = [null, ...DATA.categories];
  $("#chips").innerHTML = cats.map(c => `<button class="chip ${c===activeCat?"on":""}" data-cat="${esc(c ?? "")}">${esc(c ?? t("allcat"))}</button>`).join("");
  const list = DATA.series.filter(s =>
    (!activeCat || (s.categories||[]).includes(activeCat)) &&
    (!q || s.title.toLowerCase().includes(q) || (s.channel||"").toLowerCase().includes(q)));
  $("#grid").innerHTML = list.length ? list.map(card).join("") : `<div class="empty">${t("noresult")}</div>`;
}

function showView(v){
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.view === v));
  $("#view-home").classList.toggle("hidden", v !== "home");
  $("#view-all").classList.toggle("hidden", v !== "all");
  if (v === "all") renderAll();
  window.scrollTo({ top:0, behavior:"smooth" });
}

// ---------- Fiche série ----------
function openSeries(id){
  const s = byId(id); if (!s) return;
  openId = id;
  const sn = new Set(seen()[s.id] || []);
  const h = history()[s.id];
  const resume = h ? h.index : 0;
  $("#sheet-head").style.background = s.poster ? `url('${s.poster}') center/cover` : `linear-gradient(135deg,hsl(${hue(s.title)} 55% 28%),#14141c)`;
  $("#sheet-head").innerHTML = `<div class="info">
    <h2>${esc(s.title)}</h2>
    <div class="sub">${s.episodes.length} ${t("eps")} · ${esc(s.channel || "")} · ${s.source === "dailymotion" ? "Dailymotion" : "YouTube"}</div>
    <div class="cats">${(s.categories||[]).map(c => `<span>${esc(c)}</span>`).join("")}</div>
    ${s.description ? `<p style="margin-bottom:14px;color:#cfcfd8">${esc(s.description)}</p>` : ""}
    <button class="btn play" data-play="${esc(s.id)}" data-index="${resume}">${t("watch")}${h && s.episodes[resume]?.num != null ? ` · ${t("ep")} ${s.episodes[resume].num}` : ""}</button>
  </div>`;
  $("#episodes").innerHTML = s.episodes.map((e, i) => `
    <div class="ep ${sn.has(e.id) ? "seen" : ""}" data-play="${esc(s.id)}" data-index="${i}">
      <div class="poster-wrap">${posterHTML(e.thumb, e.title)}</div>
      <div class="meta">${e.num != null ? `<div class="n">${t("ep")} ${e.num}</div>` : ""}${esc(e.title)}</div>
    </div>`).join("");
  $("#series").classList.remove("hidden");
  document.body.style.overflow = "hidden";
}
function closeSeries(){ openId = null; $("#series").classList.add("hidden"); document.body.style.overflow = "" }

// ---------- Lecteur ----------
function play(id, index){
  const s = byId(id); if (!s) return;
  if (index == null){ const h = history()[s.id]; index = h ? h.index : 0 }
  index = Math.max(0, Math.min(s.episodes.length - 1, +index));
  current = { s, index };
  const ep = s.episodes[index];
  $("#frame").src = embedURL(s, ep);
  $("#ext").href = watchURL(s, ep);
  $("#ext").title = t("open");
  $("#player-title").textContent = ep.num != null ? `${s.title} — ${t("ep")} ${ep.num}` : ep.title;
  $("#prev").disabled = index === 0;
  $("#next").disabled = index === s.episodes.length - 1;
  $("#player").classList.remove("hidden");
  document.body.style.overflow = "hidden";
  markWatched(s, index);
}
function closePlayer(){
  $("#frame").src = "about:blank";
  $("#player").classList.add("hidden");
  current = null;
  renderRows();
  if ($("#series").classList.contains("hidden")) document.body.style.overflow = "";
  else openSeries(openId);
}
const step = d => current && play(current.s.id, current.index + d);

// ---------- Langue ----------
function applyLang(){
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach(el => el.textContent = t(el.dataset.i18n));
  $("#search").placeholder = t("search");
  $("#lang").textContent = lang === "ar" ? "FR" : "عربي";
  $("#prev").textContent = lang === "ar" ? "›" : "‹";
  $("#next").textContent = lang === "ar" ? "‹" : "›";
}

// ---------- Événements ----------
document.addEventListener("click", e => {
  if (e.target.closest("[data-close]") || e.target.id === "series") return closeSeries();
  const p = e.target.closest("[data-play]");
  if (p){ e.stopPropagation(); return play(p.dataset.play, p.dataset.index) }
  const c = e.target.closest("[data-id]");
  if (c) return openSeries(c.dataset.id);
  const chip = e.target.closest("[data-cat]");
  if (chip){ activeCat = chip.dataset.cat || null; return renderAll() }
  const tab = e.target.closest(".tab"); if (tab) return showView(tab.dataset.view);
});
$("#brand").onclick = () => showView("home");
$("#player-close").onclick = closePlayer;
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
$("#search").addEventListener("input", () => showView("all"));
$("#lang").onclick = () => { lang = lang === "ar" ? "fr" : "ar"; store.set("lang", lang); applyLang(); render() };
document.addEventListener("keydown", e => {
  if (e.key === "Escape"){ if (!$("#player").classList.contains("hidden")) closePlayer(); else closeSeries() }
  if (!$("#player").classList.contains("hidden")){
    if (e.key === "ArrowRight") step(lang === "ar" ? -1 : 1);
    if (e.key === "ArrowLeft")  step(lang === "ar" ? 1 : -1);
  }
});

// ---------- Chargement ----------
function render(){ renderHero(); renderRows(); if (!$("#view-all").classList.contains("hidden")) renderAll() }
async function load(){
  try {
    const r = await fetch("data/catalog.json", { cache:"no-cache" });
    if (!r.ok) throw 0;
    DATA = await r.json(); DATA.demo = false;
  } catch {
    DATA = await (await fetch("data/catalog.sample.json")).json(); DATA.demo = true;
  }
  document.title = $("#brand").textContent = DATA.site_name || "CineF";
  $("#demo").classList.toggle("hidden", !DATA.demo);
  render();
}
applyLang();
load();
