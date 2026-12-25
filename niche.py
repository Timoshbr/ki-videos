"""Tägliche Nischen-Prüfung: Läuft unsere Nische noch, oder gibt es eine bessere?

Nutzt nur die kostenlose YouTube-Schnittstelle (keine vidIQ-Credits). TikTok und Instagram sind darin nicht enthalten.
"""
import datetime as dt
import json
import re
import statistics
from zoneinfo import ZoneInfo

from recherche import youtube

# Nischen, die sich vollständig am Computer erzeugen lassen
NISCHEN = {
    "Katastrophen-Simulationen": ["tornado simulation 3d", "tsunami simulation animation", "meteor impact simulation"],
    "Crashtest-Simulationen": ["car crash simulation 3d", "train crash simulation animation"],
    "Flut- und Damm-Simulationen": ["dam break simulation", "flood simulation 3d animation"],
    "Abriss und Zerstörung": ["building demolition simulation blender", "destruction simulation 3d"],
    "Weltraum-Kollisionen": ["planet collision simulation", "black hole simulation animation"],
    "Schiffe im Sturm": ["ship in storm simulation 3d", "ship sinking animation 3d"],
    "Größenvergleiche in 3D": ["size comparison 3d animation"],
    "Kettenreaktionen": ["domino chain reaction simulation 3d"],
}
# Formate, die Timo nicht will
AUS = re.compile(r"\b(challenge|how many|level|who wins|marble race|which|quiz|gameplay|roblox|minecraft|beamng|gta)\b", re.I)


def sekunden(dauer):
    teile = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dauer or "")
    if not teile:
        return 0
    h, m, s = (int(x or 0) for x in teile.groups())
    return h * 3600 + m * 60 + s


def messen(suchen, jetzt):
    seit = (jetzt - dt.timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = {}
    for suche in suchen:
        treffer = youtube("search", part="id", type="video", q=suche + " #shorts", videoDuration="short",
                          order="viewCount", publishedAfter=seit, maxResults=25)
        ids.update({t["id"]["videoId"]: None for t in treffer.get("items", [])})
    alle, videos = list(ids), []
    for i in range(0, len(alle), 50):
        for v in youtube("videos", part="snippet,statistics,contentDetails", id=",".join(alle[i:i + 50])).get("items", []):
            titel = v["snippet"]["title"]
            if AUS.search(titel) or sekunden(v["contentDetails"].get("duration")) > 180:
                continue
            start = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            tage = max((jetzt - start).total_seconds() / 86400, 1)
            aufrufe = int(v["statistics"].get("viewCount", 0))
            videos.append({"titel": titel, "konto": v["snippet"]["channelTitle"], "aufrufe": aufrufe,
                           "pro_tag": aufrufe / tage, "url": "https://www.youtube.com/shorts/" + v["id"]})
    videos.sort(key=lambda x: x["pro_tag"], reverse=True)
    beste = videos[:15]
    if not beste:
        return None
    breite = sum(v["aufrufe"] >= 100_000 for v in videos)
    punkte = statistics.median(v["pro_tag"] for v in beste) * (1 + min(breite, 20) / 10)
    b = beste[0]
    return {"punkte": round(punkte), "starke_videos": breite,
            "beispiel": {"titel": b["titel"], "konto": b["konto"], "aufrufe": b["aufrufe"], "url": b["url"]}}


def bewerte(rang, verlauf, aktuell):
    """Eine andere Nische gilt erst als besser, wenn sie an drei Tagen hintereinander klar vorne liegt."""
    punkte = {r["name"]: r["punkte"] for r in rang}
    eigene = punkte.get(aktuell, 0)
    besser = beobachtet = None
    for r in rang:
        if r["name"] == aktuell or r["punkte"] <= 1.5 * eigene:
            continue
        letzte = verlauf[-2:]
        stabil = len(letzte) == 2 and all(t["punkte"].get(r["name"], 0) > 1.5 * t["punkte"].get(aktuell, 0) for t in letzte)
        if stabil:
            besser = r
        else:
            beobachtet = r
        break
    frueher = [t["punkte"][aktuell] for t in verlauf[-7:] if t["punkte"].get(aktuell)]
    warnung = ""
    if len(frueher) >= 3 and eigene < .5 * statistics.median(frueher):
        warnung = f"{aktuell} läuft gerade deutlich schwächer als in den letzten Tagen."
    return besser, beobachtet, warnung


def main():
    jetzt = dt.datetime.now(dt.timezone.utc)
    ort = jetzt.astimezone(ZoneInfo("Europe/Berlin"))
    with open("daten/nische.json", encoding="utf-8") as datei:
        aktuell = json.load(datei)["nische"]
    try:
        with open("daten/nische_check.json", encoding="utf-8") as datei:
            verlauf = json.load(datei)["verlauf"]
    except (OSError, KeyError, ValueError):
        verlauf = []
    rang = []
    for name, suchen in NISCHEN.items():
        ergebnis = messen(suchen, jetzt)
        if ergebnis:
            rang.append({"name": name, **ergebnis})
    if not any(r["name"] == aktuell for r in rang):
        raise SystemExit("Für die eigene Nische kamen keine Daten an, nichts geändert.")
    rang.sort(key=lambda r: r["punkte"], reverse=True)
    heute = ort.strftime("%Y-%m-%d")
    verlauf = [t for t in verlauf if t["datum"] != heute]
    besser, beobachtet, warnung = bewerte(rang, verlauf, aktuell)
    verlauf = (verlauf + [{"datum": heute, "punkte": {r["name"]: r["punkte"] for r in rang}}])[-30:]
    with open("daten/nische_check.json", "w", encoding="utf-8") as datei:
        json.dump({"stand": ort.strftime("%d.%m.%Y, %H:%M Uhr"), "aktuell": aktuell, "besser": besser,
                   "beobachtet": beobachtet, "warnung": warnung, "rang": rang, "verlauf": verlauf},
                  datei, ensure_ascii=False, indent=1)
    for r in rang:
        print(r["punkte"], r["starke_videos"], r["name"])
    print("besser:", besser and besser["name"], "| beobachtet:", beobachtet and beobachtet["name"], "|", warnung)


if __name__ == "__main__":
    main()
