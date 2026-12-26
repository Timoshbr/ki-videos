"""Holt das neueste Video von @Bitbulldaily und lässt das Wichtigste zusammenfassen -> daten/bitbull.json"""
import datetime as dt
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

from recherche import youtube
from niche import sekunden

ZIEL = pathlib.Path("daten/bitbull.json")
MODELLE = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
AUFTRAG = """Fasse dieses Video eines YouTubers über Bitcoin auf Deutsch zusammen. Nur was im Video wirklich gesagt oder gezeigt wird,
nichts ergänzen, keine eigene Meinung. In eigenen Worten, kurze Sätze. Kurse nur nennen, wenn du sie sicher gehört oder gesehen hast.
Antworte als JSON: {"einschaetzung": "steigend"|"fallend"|"neutral"|"gemischt",
"kernaussagen": [höchstens 5 kurze Sätze], "marken": [{"preis": "Zahl mit Währung", "bedeutung": "kurz"}],
"szenarien": [höchstens 3 kurze Sätze], "warnungen": [höchstens 3 kurze Sätze]}"""


def kanal_videos(teile="snippet,contentDetails,liveStreamingDetails"):
    """Kanal und seine letzten Uploads; Livestreams tragen liveStreamingDetails."""
    kanal = youtube("channels", part="contentDetails,snippet", forHandle="@Bitbulldaily")["items"][0]
    liste = kanal["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [t["contentDetails"]["videoId"] for t in
           youtube("playlistItems", part="contentDetails", playlistId=liste, maxResults=25)["items"]]
    return kanal, youtube("videos", part=teile, id=",".join(ids))["items"]


def neuestes():
    kanal, videos = kanal_videos()
    # Livestreams übernimmt bitbull_live.py
    videos = [v for v in videos if "liveStreamingDetails" not in v]
    # keine Shorts, keine laufenden oder angekündigten Livestreams
    fertig = [v for v in videos if v["snippet"].get("liveBroadcastContent", "none") == "none"
              and sekunden(v["contentDetails"].get("duration")) > 180]
    v = max(fertig, key=lambda x: x["snippet"]["publishedAt"])
    return {"id": v["id"], "titel": v["snippet"]["title"], "kanal": kanal["snippet"]["title"],
            "datum": v["snippet"]["publishedAt"], "link": "https://www.youtube.com/watch?v=" + v["id"]}


def fasse(video, auftrag=AUFTRAG, fps=None):
    teil = {"file_data": {"file_uri": video["link"]}}
    if fps:
        teil["video_metadata"] = {"fps": fps}
    daten = json.dumps({"contents": [{"parts": [teil, {"text": auftrag}]}],
                        "generationConfig": {"responseMimeType": "application/json",
                                             "mediaResolution": "MEDIA_RESOLUTION_LOW"}}).encode()
    fehler = None
    for modell in MODELLE:
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{modell}:generateContent", data=daten,
            headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try:
            with urllib.request.urlopen(req, timeout=600) as antwort:
                roh = json.loads(antwort.read())
            text = "".join(p.get("text", "") for p in roh["candidates"][0]["content"]["parts"] if not p.get("thought"))
            return {**json.loads(text), "modell": modell}
        except urllib.error.HTTPError as e:
            fehler = f"{modell}: HTTP {e.code} {e.read()[:300]!r}"
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            fehler = f"{modell}: {e!r}"
        print(fehler)
        time.sleep(15)
    raise RuntimeError(fehler)


def main():
    alt = json.loads(ZIEL.read_text(encoding="utf-8")) if ZIEL.exists() else {}
    video = neuestes()
    if alt.get("id") == video["id"] and alt.get("kernaussagen"):
        print("Kein neues Video.")
        return
    versuche = alt.get("versuche", 0) if alt.get("id") == video["id"] else 0
    if versuche >= 6:
        print("Schon sechsmal vergeblich versucht.")
        return
    try:
        video.update(fasse(video))
    except RuntimeError as e:
        video.update(fehler=str(e)[:400], versuche=versuche + 1)
    video["stand"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    ZIEL.parent.mkdir(exist_ok=True)
    ZIEL.write_text(json.dumps(video, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
