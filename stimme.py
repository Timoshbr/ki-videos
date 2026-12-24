"""Baustein 3a: vertont das neueste Skript mit ElevenLabs, eine MP3 je Szene."""
import glob
import json
import os
import urllib.error
import urllib.request

API = "https://api.elevenlabs.io/v1/text-to-speech/"
MODELL = os.environ.get("ELEVEN_MODELL") or "eleven_multilingual_v2"
STIMME = os.environ.get("ELEVEN_STIMME") or "JBFqnCBsd6RMkjVDRZzb"
# Wörter, die falsch klingen: "Wort": "so sprechen"
AUSSPRACHE = {}


def sprich(text, davor="", danach=""):
    for wort, ersatz in AUSSPRACHE.items():
        text = text.replace(wort, ersatz)
    daten = {"text": text, "model_id": MODELL, "previous_text": davor, "next_text": danach}
    req = urllib.request.Request(
        API + STIMME + "?output_format=mp3_44100_128", data=json.dumps(daten).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": os.environ["ELEVENLABS_API_KEY"]})
    with urllib.request.urlopen(req, timeout=180) as antwort:
        return antwort.read()


def main():
    if not os.environ.get("ELEVENLABS_API_KEY"):
        raise SystemExit("ELEVENLABS_API_KEY fehlt: bitte als GitHub-Secret eintragen.")
    with open(sorted(glob.glob("skripte/*.json"))[-1], encoding="utf-8") as datei:
        texte = [z["sprechtext"] for z in json.load(datei)["szenen"]]
    texte = texte[:int(os.environ.get("SZENEN") or len(texte))]
    os.makedirs("audio", exist_ok=True)
    for i, text in enumerate(texte):
        try:
            ton = sprich(text, texte[i - 1] if i else "", texte[i + 1] if i + 1 < len(texte) else "")
        except urllib.error.HTTPError as fehler:
            raise SystemExit(f"ElevenLabs antwortet mit HTTP {fehler.code}: {fehler.read().decode()[:300]}")
        with open(f"audio/szene{i + 1:02d}.mp3", "wb") as datei:
            datei.write(ton)
    print(f"{len(texte)} Szenen vertont, {sum(map(len, texte))} Zeichen.")


if __name__ == "__main__":
    main()
