"""Baustein 1: Trend-Recherche. Sammelt Google-Suchtrends und neue, stark geklickte Shorts aus Deutschland."""
import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API = "https://www.googleapis.com/youtube/v3/"
MAX_ABOS = 100_000
# Politik und Zusammenschnitte fremden Materials lassen sich nicht sauber nachmachen
UNGEEIGNET = re.compile(r"\b(politik|afd|spd|cdu|csu|merz|twitch|leak|clips?|memes?|gta6?|realitytv|trashtv)\b", re.I)


def lade(url):
    req = urllib.request.Request(url, headers={"User-Agent": "trend-recherche"})
    with urllib.request.urlopen(req, timeout=30) as antwort:
        return antwort.read()


def google_trends():
    wurzel = ET.fromstring(lade("https://trends.google.com/trending/rss?geo=DE"))
    ergebnis = []
    for item in wurzel.iter("item"):
        werte = {kind.tag.split("}")[-1]: (kind.text or "").strip() for kind in item}
        ergebnis.append({"begriff": werte.get("title", ""), "suchen": werte.get("approx_traffic", "?")})
    return ergebnis


def youtube(pfad, **parameter):
    parameter["key"] = os.environ["YOUTUBE_API_KEY"]
    return json.loads(lade(API + pfad + "?" + urllib.parse.urlencode(parameter)))


def ist_deutsch(snippet):
    sprache = snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage")
    if sprache:
        return sprache.lower().startswith("de")
    text = (snippet["title"] + " " + snippet.get("description", "")).lower()
    woerter = set(re.findall(r"[a-zäöüß]+", text))
    return len(woerter & {"der", "das", "und", "ist", "nicht", "ich", "du", "ein", "eine", "mit", "warum", "wie"}) >= 2


def shorts(jetzt):
    seit = (jetzt - dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    gefunden = {}
    for suche in ("deutsch #shorts", "wusstest du #shorts", "erklärt #shorts"):
        treffer = youtube("search", part="id", type="video", q=suche, videoDuration="short",
                          order="viewCount", publishedAfter=seit, regionCode="DE",
                          relevanceLanguage="de", maxResults=50)
        gefunden.update({t["id"]["videoId"]: None for t in treffer.get("items", [])})
    alle = list(gefunden)
    eintraege = []
    for i in range(0, len(alle), 50):
        eintraege += youtube("videos", part="snippet,statistics", id=",".join(alle[i:i + 50])).get("items", [])
    abos = {}
    kanaele = list({v["snippet"]["channelId"] for v in eintraege})
    for i in range(0, len(kanaele), 50):
        for k in youtube("channels", part="statistics", id=",".join(kanaele[i:i + 50])).get("items", []):
            abos[k["id"]] = int(k["statistics"].get("subscriberCount", 0))
    videos = []
    for v in eintraege:
        # Nur Nischen-Kanäle: große Kanäle und Prominente lassen sich nicht nachmachen
        if abos.get(v["snippet"]["channelId"], MAX_ABOS + 1) > MAX_ABOS or UNGEEIGNET.search(v["snippet"]["title"]) or not ist_deutsch(v["snippet"]):
            continue
        start = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        stunden = max((jetzt - start).total_seconds() / 3600, 1)
        aufrufe = int(v["statistics"].get("viewCount", 0))
        videos.append({"titel": v["snippet"]["title"], "kanal": v["snippet"]["channelTitle"],
                       "abos": abos[v["snippet"]["channelId"]],
                       "likes": v["statistics"].get("likeCount"), "kommentare": v["statistics"].get("commentCount"),
                       "aufrufe": aufrufe, "pro_stunde": round(aufrufe / stunden),
                       "link": "https://www.youtube.com/shorts/" + v["id"]})
    return sorted(videos, key=lambda x: x["pro_stunde"], reverse=True)[:20]


def tiktok_links():
    """Liest die TikTok-Links, die der Besitzer als Kommentar in das Eingangs-Issue geschrieben hat."""
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    besitzer = repo.split("/")[0].lower()
    links = []
    for seite in range(1, 11):
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/issues/comments?per_page=100&sort=created&direction=desc&page={seite}",
            headers={"Authorization": "Bearer " + token, "User-Agent": "trend-recherche"})
        with urllib.request.urlopen(req, timeout=30) as antwort:
            kommentare = json.loads(antwort.read())
        for k in kommentare:
            if k["user"]["login"].lower() == besitzer:
                links += re.findall(r"https://(?:www\.|vm\.|vt\.)?tiktok\.com/[^\s)\]>]+", k["body"] or "")
        if len(kommentare) < 100:
            break
    return list(dict.fromkeys(links))[:30]


def tiktok():
    ergebnis = []
    for link in tiktok_links():
        eintrag = {"link": link, "titel": "(nicht lesbar)", "kanal": "?"}
        try:
            ziel = link
            if "/video/" not in ziel:  # Kurzlinks aus der Teilen-Funktion auflösen
                req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as antwort:
                    ziel = antwort.geturl()
            info = json.loads(lade("https://www.tiktok.com/oembed?url=" + urllib.parse.quote(ziel.split("?")[0], safe="")))
            eintrag.update(titel=" ".join(info.get("title", "").split()), kanal=info.get("author_name", "?"))
        except Exception as fehler:
            eintrag["titel"] = f"(nicht lesbar: {type(fehler).__name__})"
        ergebnis.append(eintrag)
    return ergebnis


def bericht(daten):
    zeilen = ["# Trends vom " + daten["zeit"], "", "## Google-Suchtrends"]
    zeilen += [f"- {t['begriff']} ({t['suchen']})" for t in daten["google"]] or ["- keine Daten"]
    zeilen += ["", "## Shorts mit den meisten Aufrufen pro Stunde"]
    zeilen += [f"- {v['pro_stunde']}/h: [{v['titel'].replace('[', '(').replace(']', ')')}]({v['link']}) von {v['kanal']}"
               for v in daten["shorts"]] or ["- keine Daten"]
    zeilen += ["", "## Deine TikTok-Links"]
    zeilen += [f"- {t['titel']} von {t['kanal']}: {t['link']}" for t in daten["tiktok"]] or ["- noch keine Links"]
    zeilen += [""] + ["**Fehler:** " + f for f in daten["fehler"]]
    return "\n".join(zeilen)


def main():
    jetzt = dt.datetime.now(dt.timezone.utc)
    daten = {"zeit": jetzt.strftime("%d.%m.%Y %H:%M UTC"), "google": [], "shorts": [], "tiktok": [], "fehler": []}
    for name, funktion in (("google", google_trends), ("shorts", lambda: shorts(jetzt)), ("tiktok", tiktok)):
        try:
            daten[name] = funktion()
        except Exception as fehler:  # eine Quelle darf ausfallen, ohne die andere zu stoppen
            daten["fehler"].append(f"{name}: {type(fehler).__name__} {getattr(fehler, 'code', '')}")
    with open("trends.json", "w", encoding="utf-8") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)
    os.makedirs("daten", exist_ok=True)
    with open("daten/trends.json", "w", encoding="utf-8") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)
    text = bericht(daten)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as datei:
            datei.write(text)
    if not daten["google"] and not daten["shorts"]:
        raise SystemExit("Keine Quelle hat Daten geliefert.")


if __name__ == "__main__":
    main()
