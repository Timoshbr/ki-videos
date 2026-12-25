"""Baustein 3: simuliert das Video, verwirft langweilige Entwürfe und rendert Bild und Ton."""
import base64
import glob
import json
import os
import random
import subprocess
import tempfile
import wave

import numpy as np

FPS, HZ = 30, 44100
SKALA = [261.6, 293.7, 329.6, 392.0, 440.0, 523.3, 587.3, 659.3, 784.0, 880.0, 1046.5, 1174.7, 1318.5, 1568.0, 1760.0]


def taugt(r):
    """Jede Sekunde muss etwas passieren, und am Ende braucht es einen Höhepunkt."""
    return r["erfolg"] and 62 <= r["dauer"] <= 82 and r["luecke"] <= 1.1


def klang(freq, dauer, laut):
    t = np.arange(int(HZ * dauer)) / HZ
    return laut * (np.sin(2 * np.pi * freq * t) + .3 * np.sin(4 * np.pi * freq * t)) * np.exp(-t * 5 / dauer) * np.minimum(1, t * 400)


def tonspur(ereignisse, dauer, ziel):
    spur = np.zeros(int(HZ * (dauer + 2)))
    rauschen = np.random.default_rng(1).uniform(-1, 1, int(HZ * .25)) * np.exp(-np.arange(int(HZ * .25)) / HZ * 18)

    def lege(zeit, welle):
        a = int(zeit * HZ)
        b = min(len(spur), a + len(welle))
        spur[a:b] += welle[:b - a]

    zuletzt = -1
    for zeit, art, ton in ereignisse:
        if art == "tick" and zeit - zuletzt >= .035:
            lege(zeit, klang(SKALA[ton % 15], .22, .22))
            zuletzt = zeit
        elif art == "bruch":
            lege(zeit, klang(SKALA[5 + ton % 10] * 2, .4, .28))
            lege(zeit, rauschen * .25)
        elif art == "finale":
            for i, f in enumerate([523.3, 659.3, 784, 1046.5, 1318.5, 1568]):
                lege(zeit + i * .11, klang(f, 1.6, .3))
            lege(zeit, rauschen * .5)
    spur = np.tanh(spur[:int(HZ * dauer)])
    with wave.open(ziel, "wb") as datei:
        datei.setnchannels(1)
        datei.setsampwidth(2)
        datei.setframerate(HZ)
        datei.writeframes((spur * 30000).astype("<i2").tobytes())


def rendere(plan, ziel):
    from playwright.sync_api import sync_playwright
    ordner = tempfile.mkdtemp()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        seite = browser.new_page()
        seite.goto("file://" + os.path.abspath("sim.html"))
        for versuch in range(1, 61):
            seed = random.randrange(1, 10**9)
            r = seite.evaluate("a => probe(...a)", [plan["format"], seed])
            if taugt(r):
                break
        else:
            raise SystemExit("Kein spannender Durchlauf gefunden.")
        seite.evaluate("a => { starte(a[0], a[1]); titelText = a[2]; frage = a[3] }",
                       [plan["format"], seed, plan["hook"], plan["frage"]])
        bilder = round(r["dauer"] * FPS)
        tonspur(r["ereignisse"], bilder / FPS, ordner + "/ton.wav")
        ff = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
             "-i", ordner + "/ton.wav", "-af", "loudnorm=I=-14:TP=-1.5", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2",
             "-t", f"{bilder / FPS:.4f}", "-movflags", "+faststart", ziel], stdin=subprocess.PIPE)
        for _ in range(bilder):
            ff.stdin.write(base64.b64decode(seite.evaluate("bild()")))
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg ist fehlgeschlagen.")
        browser.close()
    return {"dauer": bilder / FPS, "luecke": r["luecke"], "ereignisse": len(r["ereignisse"]),
            "verworfen": versuch - 1, "seed": seed}


def main():
    with open(sorted(glob.glob("skripte/*.json"))[-1], encoding="utf-8") as datei:
        plan = json.load(datei)
    os.makedirs("video", exist_ok=True)
    bericht = rendere(plan, "video/video.mp4")
    with open("video/bericht.json", "w", encoding="utf-8") as datei:
        json.dump(bericht, datei)
    print(bericht)


if __name__ == "__main__":
    main()
