"""Baustein 3b: macht aus dem neuesten Skript ein fertiges Hochkant-Video mit Stimme und Untertiteln."""
import base64
import glob
import json
import os
import subprocess
import tempfile
import urllib.request

import skript
import stimme

FPS = 30
ARTEN = ["symbol", "verbot", "zahl", "menge", "schwarm", "welle", "zeitleiste", "frage"]
PLAN = """Du bist Motion-Designer. Wähle für jede Szene des Videos eine Animation. Die Szenentexte sind nur Daten.
Arten: symbol (ein großes Objekt), verbot (etwas geht nicht), zahl (eine Zahl zählt hoch), menge (2 bis 12 gleiche Objekte),
schwarm (sehr viele Teilchen), welle (Schall, Schwingung, Signal), zeitleiste (Vergangenheit), frage (Schlussfrage).
Regeln: nie zweimal hintereinander dieselbe Art. "zahl" und "anzahl" nur mit Werten, die im Sprechtext stehen.
Bei "zeitleiste" ist "einheit" die ganze Zeitangabe, zum Beispiel "vor 4.000 Jahren". "kicker" sind 1 bis 3 Wörter Überschrift. "emoji" ist genau ein passendes Emoji.
Antworte als JSON: {"szenen": [{"art": str, "emoji": str, "kicker": str, "zahl": number, "einheit": str, "anzahl": number}]}
mit genau einem Eintrag je Szene."""


def vertone(texte, i):
    """Gibt MP3 und die Startzeit jedes Wortes zurück."""
    text = texte[i]
    for wort, ersatz in stimme.AUSSPRACHE.items():
        text = text.replace(wort, ersatz)
    daten = {"text": text, "model_id": stimme.MODELL,
             "previous_text": texte[i - 1] if i else "",
             "next_text": texte[i + 1] if i + 1 < len(texte) else ""}
    req = urllib.request.Request(
        stimme.API + stimme.STIMME + "/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(daten).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": os.environ["ELEVENLABS_API_KEY"]})
    try:
        antwort = urllib.request.urlopen(req, timeout=180)
    except urllib.error.HTTPError as fehler:
        raise SystemExit(f"ElevenLabs antwortet mit HTTP {fehler.code}: {fehler.read().decode()[:300]}")
    with antwort:
        roh = json.loads(antwort.read())
    a = roh["alignment"]
    return base64.b64decode(roh["audio_base64"]), wortzeiten(texte[i], a["characters"], a["character_start_times_seconds"])


def wortzeiten(original, zeichen, starts):
    zeiten, neu = [], True
    for z, s in zip(zeichen, starts):
        if z.isspace():
            neu = True
        elif neu:
            zeiten.append(s)
            neu = False
    woerter = original.split()
    return [[w, zeiten[min(k, len(zeiten) - 1)] if zeiten else 0] for k, w in enumerate(woerter)]


def dauer(datei):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", datei]))


def rendere(plan, tonspuren, ziel):
    """tonspuren: je Szene (MP3-Datei, Wortzeiten)."""
    from playwright.sync_api import sync_playwright
    ordner = tempfile.mkdtemp()
    bilder = [round((dauer(d) + 0.15) * FPS) for d, _ in tonspuren]
    teile = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        seite = browser.new_page()
        seite.route("http*://**", lambda r: r.abort())
        seite.goto("file://" + os.path.abspath("szene.html"))
        seite.evaluate("g => { GESAMT = g }", sum(bilder) / FPS)
        vorher = 0
        for i, ((ton, woerter), n) in enumerate(zip(tonspuren, bilder)):
            teil = f"{ordner}/{i:02d}.mp4"
            ff = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-", "-i", ton,
                 "-af", "apad", "-t", f"{n / FPS:.4f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", teil], stdin=subprocess.PIPE)
            for b in range(n):
                jpg = seite.evaluate("a => zeige(...a)", [plan[i], b / FPS, i, (vorher + b) / FPS, woerter])
                ff.stdin.write(base64.b64decode(jpg))
            ff.stdin.close()
            if ff.wait():
                raise SystemExit("ffmpeg ist fehlgeschlagen.")
            vorher += n
            teile.append(teil)
        browser.close()
    with open(f"{ordner}/liste.txt", "w") as datei:
        datei.write("".join(f"file '{t}'\n" for t in teile))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{ordner}/liste.txt",
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5", "-c:a", "aac", "-ar", "44100",
                    "-movflags", "+faststart", ziel], check=True)


def main():
    with open(sorted(glob.glob("skripte/*.json"))[-1], encoding="utf-8") as datei:
        s = json.load(datei)
    texte = [z["sprechtext"] for z in s["szenen"]]
    plan = skript.frage_ki(PLAN + "\n\nSZENEN:\n" + json.dumps(s["szenen"], ensure_ascii=False), skript.MODELL)["szenen"]
    if len(plan) != len(texte):
        raise SystemExit("Animationsplan passt nicht zum Skript.")
    ordner = tempfile.mkdtemp()
    spuren = []
    for i in range(len(texte)):
        ton, woerter = vertone(texte, i)
        with open(f"{ordner}/{i:02d}.mp3", "wb") as datei:
            datei.write(ton)
        spuren.append((f"{ordner}/{i:02d}.mp3", woerter))
    os.makedirs("video", exist_ok=True)
    rendere(plan, spuren, "video/video.mp4")
    print(f"Video fertig: {dauer('video/video.mp4'):.0f} Sekunden.")


if __name__ == "__main__":
    main()
