"""
Récupère les playlists (= séries) de chaînes YouTube et de comptes Dailymotion,
sans clé API, et écrit data/catalog.json.

  YouTube     : yt-dlp en mode "flat" (lit seulement les listes, ne télécharge rien)
  Dailymotion : API publique https://api.dailymotion.com (pas de clé nécessaire)
  Découverte  : recherche YouTube + Dailymotion chaque nuit, ne garde que les comptes vérifiés

Usage : python scraper.py
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from yt_dlp import YoutubeDL

ROOT = Path(__file__).parent
CONFIG_PATH = ROOT / "config.json"
OUT_PATH = ROOT / "data" / "catalog.json"

YDL_OPTS = {
    "extract_flat": "in_playlist",
    "skip_download": True,
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": True,
}

DM_API = "https://api.dailymotion.com"
HIDDEN_TITLES = {"[Private video]", "[Deleted video]", "[Vidéo privée]", "[Vidéo supprimée]"}

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
# "الحلقة 5", "الحلقات الطويلة 7", "الحلقة الطويلة 3", "الجزء 2", "Bölüm 12", "Episode 4"
EP_RE = re.compile(
    r"(?:حلق(?:ة|ه|ات)|الجزء|جزء|episode|épisode|\bep\.?|bölüm|bolum)\s*[:#-]?\s*"
    r"(?:(?:ال)?(?:طويل|قصير)(?:ة|ه)?\s*)?(?:رقم\s*)?(\d{1,4})", re.I)


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- YouTube
def yt_playlist_urls_of_channel(url, ydl):
    url = url.rstrip("/")
    if not url.endswith("/playlists"):
        url += "/playlists"
    info = ydl.extract_info(url, download=False) or {}
    urls = []
    for e in info.get("entries") or []:
        if not e:
            continue
        pid = e.get("id")
        u = e.get("url") or (f"https://www.youtube.com/playlist?list={pid}" if pid else None)
        if u:
            urls.append(u)
    return urls


def yt_playlist(url, ydl):
    info = ydl.extract_info(url, download=False)
    if not info:
        return None
    eps, seen_ids = [], set()
    for e in info.get("entries") or []:
        if not e or not e.get("id") or e["id"] in seen_ids:
            continue
        if not (e.get("title") or "").strip() or e.get("title") in HIDDEN_TITLES:
            continue
        seen_ids.add(e["id"])
        eps.append({
            "id": e["id"],
            "title": e.get("title") or "",
            "thumb": f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg",
            "duration": e.get("duration"),
        })
    return {
        "id": f"yt_{info.get('id')}",
        "source": "youtube",
        "title": info.get("title") or "",
        "channel": info.get("channel") or info.get("uploader") or "",
        "url": info.get("webpage_url") or url,
        "episodes": eps,
    }


def yt_discover_channels(cfg, ydl):
    """Cherche sur YouTube des vidéos de séries doublées et garde uniquement
    les chaînes VÉRIFIÉES (badge officiel) qui ne sont pas déjà dans la config."""
    d = cfg.get("discover") or {}
    if not d.get("enabled"):
        return []
    known = {c["url"].rstrip("/").split("/")[-1] for c in cfg.get("youtube", [])}
    blocked = set(d.get("blocked_channels", []))
    found = {}
    for q in d.get("queries", []):
        log(f"[Découverte] recherche « {q} »")
        info = ydl.extract_info(f"ytsearch{d.get('results_per_query', 40)}:{q}", download=False) or {}
        for e in info.get("entries") or []:
            if not e:
                continue
            cid = e.get("channel_id")
            if not cid or cid in known or cid in blocked or cid in found:
                continue
            if d.get("verified_only", True) and not e.get("channel_is_verified"):
                continue
            found[cid] = e.get("channel") or cid
    for cid, name in found.items():
        log(f"  + chaîne officielle trouvée : {name}")
    must = d.get("playlist_must_contain", ["مسلسل", "مدبلج", "فيلم"])
    return [{"url": f"https://www.youtube.com/channel/{cid}", "category": name, "title_must_contain": must}
            for cid, name in list(found.items())[: d.get("max_channels", 10)]]


# ---------------------------------------------------------------- Dailymotion
def dm_get(path, **params):
    r = requests.get(DM_API + path, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def dm_paged(path, **params):
    page = 1
    while True:
        d = dm_get(path, limit=100, page=page, **params)
        yield from d.get("list", [])
        if not d.get("has_more"):
            break
        page += 1


def dm_playlist_ids_of_user(user):
    return [p["id"] for p in dm_paged(f"/user/{user}/playlists", fields="id")]


def dm_discover_users(cfg):
    """Même principe que YouTube : recherche sur Dailymotion et ne garde que
    les comptes VÉRIFIÉS (partenaires officiels)."""
    d = cfg.get("discover") or {}
    if not d.get("enabled") or not d.get("dailymotion", True):
        return []
    known = {(u["user"] if isinstance(u, dict) else u) for u in cfg.get("dailymotion_users", [])}
    blocked = set(d.get("blocked_channels", []))
    found = {}
    for q in d.get("queries", []):
        log(f"[Découverte Dailymotion] « {q} »")
        try:
            data = dm_get("/videos", search=q, limit=100,
                          fields="owner.id,owner.username,owner.screenname,owner.verified")
        except Exception as e:
            log("  recherche impossible :", e)
            continue
        for v in data.get("list", []):
            uid = v.get("owner.username") or v.get("owner.id")
            if not uid or uid in known or uid in blocked or uid in found:
                continue
            if d.get("verified_only", True) and not v.get("owner.verified"):
                continue
            found[uid] = v.get("owner.screenname") or uid
    for uid, name in found.items():
        log(f"  + compte officiel trouvé : {name}")
    must = d.get("playlist_must_contain", ["مسلسل", "مدبلج", "فيلم"])
    return [{"user": uid, "category": name, "title_must_contain": must}
            for uid, name in list(found.items())[: d.get("max_channels", 10)]]


def dm_playlist(pid):
    meta = dm_get(f"/playlist/{pid}", fields="id,name,owner.screenname")
    eps = [{
        "id": v["id"],
        "title": v.get("title") or "",
        "thumb": v.get("thumbnail_480_url"),
        "duration": v.get("duration"),
    } for v in dm_paged(f"/playlist/{pid}/videos", fields="id,title,thumbnail_480_url,duration")]
    return {
        "id": f"dm_{pid}",
        "source": "dailymotion",
        "title": meta.get("name") or "",
        "channel": meta.get("owner.screenname") or "",
        "url": f"https://www.dailymotion.com/playlist/{pid}",
        "episodes": eps,
    }


# ---------------------------------------------------------------- Nettoyage
def episode_number(title):
    m = EP_RE.search(title.translate(AR_DIGITS))
    return int(m.group(1)) if m else None


def sort_episodes(eps):
    nums = [episode_number(e["title"]) for e in eps]
    for e, n in zip(eps, nums):
        e["num"] = n
    known = sum(n is not None for n in nums)
    if eps and known >= len(eps) * 0.7:
        eps.sort(key=lambda e: (e["num"] is None, e["num"] or 0))
    return eps


def clean_title(t):
    t = re.sub(r"\s+", " ", t or "").strip(" -|–")
    return t


def categorize(series, rules, base_cat):
    cats = [base_cat] if base_cat else []
    hay = series["title"].lower()
    for cat, words in rules.items():
        if any(w.lower() in hay for w in words):
            cats.append(cat)
    return list(dict.fromkeys(cats))


def keep(series, flt):
    t = series["title"].lower()
    must = [w.lower() for w in flt.get("title_must_contain", [])]
    if must and not any(w in t for w in must):
        return False
    if any(w.lower() in t for w in flt.get("title_exclude", [])):
        return False
    return len(series["episodes"]) >= flt.get("min_episodes", 1)


# ---------------------------------------------------------------- Main
def run():
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    flt = cfg.get("filters", {})
    rules = cfg.get("category_rules", {})
    overrides = cfg.get("overrides", {})

    old = {}
    if OUT_PATH.exists():
        try:
            old = {s["id"]: s for s in json.loads(OUT_PATH.read_text(encoding="utf-8"))["series"]}
        except Exception:
            pass

    jobs = []  # (type, argument, catégorie de base, mots obligatoires)
    with YoutubeDL(YDL_OPTS) as ydl:
        try:
            discovered = yt_discover_channels(cfg, ydl)
        except Exception as e:
            log("  découverte impossible :", e)
            discovered = []
        for src in cfg.get("youtube", []) + discovered:
            log(f"[YouTube] chaîne {src['url']}")
            for u in yt_playlist_urls_of_channel(src["url"], ydl):
                jobs.append(("yt", u, src.get("category"), src.get("title_must_contain")))
        try:
            dm_found = dm_discover_users(cfg)
        except Exception as e:
            log("  découverte Dailymotion impossible :", e)
            dm_found = []
        for user in cfg.get("dailymotion_users", []) + dm_found:
            name = user["user"] if isinstance(user, dict) else user
            cat = user.get("category") if isinstance(user, dict) else None
            must = user.get("title_must_contain") if isinstance(user, dict) else None
            log(f"[Dailymotion] compte {name}")
            try:
                for pid in dm_playlist_ids_of_user(name):
                    jobs.append(("dm", pid, cat, must))
            except Exception as e:
                log("  erreur:", e)
        for p in cfg.get("playlists", []):
            u = p["url"] if isinstance(p, dict) else p
            cat = p.get("category") if isinstance(p, dict) else None
            if "dailymotion" in u:
                jobs.append(("dm", u.rstrip("/").split("/")[-1], cat, None))
            else:
                jobs.append(("yt", u, cat, None))

        seen_pl, uniq = set(), []
        for j in jobs:
            if j[1] not in seen_pl:
                seen_pl.add(j[1])
                uniq.append(j)
        jobs = uniq
        log(f"{len(jobs)} playlists à lire")
        ep_ex = [w.lower() for w in flt.get("episode_exclude", [])]
        series = []
        for i, (kind, arg, cat, must) in enumerate(jobs, 1):
            try:
                s = yt_playlist(arg, ydl) if kind == "yt" else dm_playlist(arg)
            except Exception as e:
                log(f"  [{i}/{len(jobs)}] erreur {arg}: {e}")
                continue
            if not s:
                continue
            s["title"] = clean_title(s["title"])
            if not keep(s, flt) or (must and not any(w in s["title"] for w in must)):
                log(f"  [{i}/{len(jobs)}] ignorée : {s['title']}")
                continue
            s["episodes"] = [e for e in s["episodes"] if not any(w in e["title"].lower() for w in ep_ex)]
            if len(s["episodes"]) < flt.get("min_episodes", 1):
                continue
            sort_episodes(s["episodes"])
            s["poster"] = s["episodes"][0]["thumb"]
            s["categories"] = categorize(s, rules, cat)
            s["description"] = ""
            s["first_seen"] = old.get(s["id"], {}).get("first_seen") or datetime.now(timezone.utc).isoformat()
            o = overrides.get(s["id"], {})
            s.update({k: v for k, v in o.items() if v})
            series.append(s)
            log(f"  [{i}/{len(jobs)}] {s['title']} — {len(s['episodes'])} épisodes")

    cats = []
    for s in series:
        for c in s["categories"]:
            if c not in cats:
                cats.append(c)

    OUT_PATH.parent.mkdir(exist_ok=True)
    OUT_PATH.write_text(json.dumps({
        "site_name": cfg.get("site_name", "Séries"),
        "updated": datetime.now(timezone.utc).isoformat(),
        "categories": cats,
        "series": series,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"OK : {len(series)} séries écrites dans {OUT_PATH}")
    return len(series)


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
