"""Trend-Suche für TikTok und Instagram über vidIQ. Eine Abfrage (5 Credits) pro Lauf."""
import json
import os
import urllib.error
import urllib.request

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


def main():
    if not os.environ.get("VIDIQ_API_KEY"):
        raise SystemExit("VIDIQ_API_KEY fehlt: bitte als GitHub-Secret eintragen.")
    try:
        sende({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "trend-recherche", "version": "1"}}})
        sende({"jsonrpc": "2.0", "method": "notifications/initialized"})
        treffer = werkzeug(2, "vidiq_instagram_tiktok_outlier_search", {
            "query": "Nischen-Videos ohne Gesicht zum Nachmachen: Wissen, Erklärvideos, Animationen, Simulationen, Vergleiche, Rankings",
            # Nur kleine und mittlere Accounts, deren Video weit über ihrem Normalwert liegt
            "followersMin": 500, "followersMax": 100000, "outlierScoreMin": 3, "viewsMin": 50000,
            "resultsPerPlatform": 15,
            "audienceQuery": "Culture/Region: Germany/German; Global: false; Demographics: German-speaking viewers 16-35;",
            "descriptionLanguage": ["de"]})
    except urllib.error.HTTPError as fehler:
        raise SystemExit(f"vidIQ antwortet mit HTTP {fehler.code}. Bei 401/403 stimmt der Schlüssel nicht.")
    with open("social.md", "w", encoding="utf-8") as datei:
        datei.write(treffer)
    print(treffer)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as datei:
            datei.write(treffer)


if __name__ == "__main__":
    main()
