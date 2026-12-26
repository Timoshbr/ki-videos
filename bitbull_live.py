"""Verfolgt nur die Livestreams von @Bitbulldaily -> daten/bitbull_live.json

Nur der aktuelle Stream zählt. Zusammenfassen geht erst, wenn YouTube nach dem Ende die Aufzeichnung fertig hat.
Zwei Stunden nach dem Ende wird alles gelöscht; ältere Streams werden nie ausgewertet."""
import datetime as dt
import json
import pathlib

from bitbull import fasse, kanal_videos
from niche import sekunden

ZIEL = pathlib.Path("daten/bitbull_live.json")
HALTBAR = dt.timedelta(hours=2)
AUFTRAG = """Das ist die Aufzeichnung eines Livestreams eines YouTubers über Bitcoin. Schreibe auf Deutsch die wichtigsten Informationen heraus.
Nur was im Stream wirklich gesagt oder gezeigt wird, nichts ergänzen, keine eigene Meinung. In eigenen Worten, kurze Sätze.
Smalltalk, Werbung und Grüße weglassen. Hat sich seine Meinung im Stream geändert, zählt der letzte Stand. Kurse nur nennen, wenn du sie sicher gehört oder gesehen hast.
Antworte als JSON: {"einschaetzung": "steigend"|"fallend"|"neutral"|"gemischt",
"kernaussagen": [höchstens 6 kurze Sätze, das Wichtigste zuerst], "marken": [{"preis": "Zahl mit Währung", "bedeutung": "kurz"}],
"szenarien": [höchstens 3 kurze Sätze], "warnungen": [höchstens 3 kurze Sätze]}"""


def kurz(v):
    d = v["liveStreamingDetails"]
    return {"id": v["id"], "titel": v["snippet"]["title"], "link": "https://www.youtube.com/watch?v=" + v["id"],
            "start": d.get("actualStartTime") or d.get("scheduledStartTime"), "ende": d.get("actualEndTime")}


def frisch(ende):
    return bool(ende) and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(ende.replace("Z", "+00:00")) < HALTBAR


def einteilen(videos):
    """Trennt in: läuft gerade, angekündigt, gerade erst beendet (höchstens zwei Stunden her)."""
    streams = [v for v in videos if "liveStreamingDetails" in v]
    art = lambda v: v["snippet"].get("liveBroadcastContent", "none")
    laeuft = [v for v in streams if art(v) == "live"]
    kommt = [v for v in streams if art(v) == "upcoming" and v["liveStreamingDetails"].get("scheduledStartTime")]
    fertig = [v for v in streams if art(v) == "none" and frisch(v["liveStreamingDetails"].get("actualEndTime"))]
    return (max(laeuft, key=lambda v: v["liveStreamingDetails"].get("actualStartTime", ""), default=None),
            min(kommt, key=lambda v: v["liveStreamingDetails"]["scheduledStartTime"], default=None),
            max(fertig, key=lambda v: v["liveStreamingDetails"]["actualEndTime"], default=None))


def main():
    alt = json.loads(ZIEL.read_text(encoding="utf-8")) if ZIEL.exists() else {}
    kanal, videos = kanal_videos()
    laeuft, kommt, fertig = einteilen(videos)
    print("Livestreams:", sum("liveStreamingDetails" in v for v in videos), "von", len(videos), "Uploads")
    neu = {"kanal": kanal["snippet"]["title"], "jetzt": laeuft and kurz(laeuft), "naechster": kommt and kurz(kommt),
           "letzter": None}
    if fertig and not laeuft:
        l = dict(alt.get("letzter") or {})  # Kopie, sonst fällt die Änderung unten nicht auf
        if l.get("id") != fertig["id"]:
            l = kurz(fertig)
        if not l.get("kernaussagen") and sekunden(fertig["contentDetails"].get("duration")) > 60:
            l.pop("fehler", None)
            try:  # wenige Bilder genügen, bei langen Streams zählt der Ton
                l.update(fasse(l, AUFTRAG, fps=0.1))
            except RuntimeError as e:
                l["fehler"] = str(e)[:400]
        neu["letzter"] = l
    if neu != alt:
        ZIEL.parent.mkdir(exist_ok=True)
        ZIEL.write_text(json.dumps(neu, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
