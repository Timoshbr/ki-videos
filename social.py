"""Trend-Suche für TikTok und Instagram über vidIQ. Eine Abfrage (5 Credits) pro Lauf."""
import json
import os
import re
import urllib.error
import urllib.request

import auswahl

URL = "https://mcp.vidiq.com/mcp"
sitzung = {}


def sende(nachricht):
    kopf = {"Authorization": "Bearer " + os.environ["VIDIQ_API_KEY"], "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream", "User-Agent": "trend-recherche", **sitzung}
    req = urllib.request.Request(URL, data=json.dumps(nachricht).encode(), headers=kopf)
    with urllib.request.urlopen(req, timeout=120) as antwort:
        if antwort.headers.get("Mcp-Session-Id"):
            sitzung["Mcp-Session-Id"] = antwort.headers["Mcp-Session-Id"]
        text = antwort.read().decode("utf-8")
        art = antwort.headers.get("Content-Type", "")
    if "id" not in nachricht:
        return None
    if "event-stream" in art:
        daten = [json.loads(z[5:]) for z in text.splitlines() if z.startswith("data:")]
        daten = next(d for d in daten if d.get("id") == nachricht["id"])
    else:
        daten = json.loads(text)
    if "error" in daten:
        raise RuntimeError(daten["error"].get("message", "unbekannter Fehler"))
    return daten["result"]


def werkzeug(nummer, name, argumente):
    ergebnis = sende({"jsonrpc": "2.0", "id": nummer, "method": "tools/call",
                      "params": {"name": name, "arguments": argumente}})
    text = "\n".join(t.get("text", "") for t in ergebnis.get("content", []))
    if ergebnis.get("isError"):
        raise RuntimeError(text[:300])
    return text


def videos(text):
    """Zerlegt die Textantwort von vidIQ in einzelne Videos."""
    liste, netz = [], ""
    for block in re.split(r"\n(?=\*\*@|## )", text):
        kopf = re.match(r"## (\w+)", block)
        if kopf:
            netz = kopf[1]
            continue
        w = re.match(r'\*\*(@[^*]+)\*\* — "([\s\S]*?)"\n\s+(\S+) views \(([\d.]+)x[^)]*\) · (\S+) followers'
                     r'(?: · (\d+s))? · posted (\S+)\s+(https:\S+)', block)
        if not w:
            continue
        liste.append({"netz": netz, "konto": w[1], "titel": w[2][:200], "aufrufe": w[3], "faktor": w[4],
                      "follower": w[5], "dauer": w[6], "datum": ".".join(reversed(w[7].split("-"))), "url": w[8],
                      "beschreibung": block[w.end():][:1200]})
    return liste


def main():
    if not os.environ.get("VIDIQ_API_KEY"):
        raise SystemExit("VIDIQ_API_KEY fehlt: bitte als GitHub-Secret eintragen.")
    try:
        sende({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "trend-recherche", "version": "1"}}})
        sende({"jsonrpc": "2.0", "method": "notifications/initialized"})
        treffer = werkzeug(2, "vidiq_instagram_tiktok_outlier_search", {
            "query": "physics simulation bouncing ball escape rings, marble race, color territory battle, "
                     "ball breaking layers, satisfying simulation, Kugel Physik-Simulation",
            "audienceQuery": "Culture/Region: any; Global: true; Demographics: viewers 16-35 who like animations;",
            "descriptionLanguage": ["de", "en"], "outlierScoreMin": 3, "viewsMin": 100000, "resultsPerPlatform": 40})
    except urllib.error.HTTPError as fehler:
        raise SystemExit(f"vidIQ antwortet mit HTTP {fehler.code}. Bei 401/403 stimmt der Schlüssel nicht.")
    with open("social.md", "w", encoding="utf-8") as datei:
        datei.write(treffer)
    gefunden = videos(treffer)
    gut = auswahl.pruefe(gefunden)
    os.makedirs("daten", exist_ok=True)
    with open("daten/auswahl.json", "w", encoding="utf-8") as datei:
        json.dump(gut, datei, ensure_ascii=False, indent=2)
    print(f"{len(gut)} von {len(gefunden)} Videos sind geeignet.")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as datei:
            datei.write(f"{len(gut)} von {len(gefunden)} Videos sind geeignet.")


if __name__ == "__main__":
    main()
