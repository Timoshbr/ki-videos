"""Ton selbst erzeugen (Sturm, Grollen, Einschläge, Donner), Titel einblenden, Video zusammensetzen."""
import json
import os
import subprocess
import wave

import numpy as np

HZ = 44100
with open("bilder/ereignisse.json", encoding="utf-8") as datei:
    e = json.load(datei)
FPS, DAUER = e["fps"], e["dauer"]
N = HZ * DAUER
t = np.arange(N) / HZ
rng = np.random.default_rng(5)


def band(n, von, bis):
    """Rauschen in einem Frequenzbereich."""
    s = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / HZ)
    s *= np.clip((f - von * .6) / (von * .4 + 1), 0, 1) * np.clip((bis * 1.6 - f) / (bis * .6), 0, 1)
    s /= np.sqrt(np.maximum(f, von))
    y = np.fft.irfft(s, n)
    return y / (np.abs(y).max() + 1e-9)


def welle(tempo):
    punkte = rng.uniform(0, 1, int(DAUER * tempo) + 2)
    return np.interp(t, np.arange(len(punkte)) / tempo, punkte)


links = np.zeros(N)
rechts = np.zeros(N)
for spur in (links, rechts):  # Sturm: tiefes Grollen, Rauschen, heulende Böen
    spur += band(N, 25, 110) * (.75 + .5 * welle(1.3))
    spur += band(N, 150, 900) * (.18 + .42 * welle(.7) ** 2)
    spur += band(N, 1200, 6000) * .10 * welle(2.5) ** 2
    spur += band(N, 420, 620) * .35 * welle(.45) ** 3


def dazu(zeit, klang, pan):
    a = int(zeit * HZ)
    m = min(len(klang), N - a)
    if a < 0 or m <= 0:
        return
    links[a:a + m] += klang[:m] * (1 - pan)
    rechts[a:a + m] += klang[:m] * pan


# Einschläge und splitterndes Holz aus der Zerstörung
krach = []
for _ in range(12):
    n = int(HZ * rng.uniform(.25, .9))
    x = np.arange(n) / HZ
    k = band(n, 60, 3000) * np.exp(-x * rng.uniform(5, 11)) + np.sin(2 * np.pi * rng.uniform(38, 70) * x) * np.exp(-x * 8) * .6
    for _ in range(16):
        a = int(rng.uniform(.02, .7) * n)
        m = min(n - a, int(HZ * .03))
        k[a:a + m] += rng.uniform(-1, 1, m) * np.exp(-np.arange(m) / HZ * 140) * .45
    krach.append(k)
letzt = -1.0
menge = 0
for zeit, anzahl in e["treffer"]:
    menge += anzahl
    if zeit - letzt >= .11:
        dazu(zeit, krach[rng.integers(12)] * min(.75, .12 + menge * .025), rng.uniform(.2, .8))
        letzt, menge = zeit, 0
for i, zeit in enumerate(e["blitze"]):  # Donner kurz nach jedem Blitz
    n = int(HZ * 3.5)
    x = np.arange(n) / HZ
    knall = band(n, 30, 250) * np.exp(-x * 1.1) * 1.5 + band(n, 800, 7000) * np.exp(-x * 14)
    dazu(zeit + .25, knall * .9, .3 if i % 2 else .7)

ton = np.stack([links, rechts], 1)
ton = np.tanh(ton * .75) * np.clip(t / .4, 0, 1)[:, None] * np.clip((DAUER - t) / .8, 0, 1)[:, None]
with wave.open("ton.wav", "wb") as datei:
    datei.setnchannels(2)
    datei.setsampwidth(2)
    datei.setframerate(HZ)
    datei.writeframes((ton * 30000).astype("<i2").tobytes())

# auf dem eigenen PC setzt studio.py Schrift und ffmpeg
SCHRIFT = os.environ.get("SCHRIFT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")


def text(inhalt, y, groesse, farbe):
    deck = "if(lt(t\\,3.6)\\,1\\,max(0\\,(4.2-t)/0.6))"
    return (f"drawtext=fontfile='{SCHRIFT}':text='{inhalt}':fontcolor={farbe}:fontsize={groesse}:borderw=8:"
            f"bordercolor=black:x=(w-tw)/2:y={y}:alpha='{deck}':enable='lt(t,4.2)'")


filter_ = ",".join(["scale=1080:1920:flags=lanczos", "unsharp=5:5:0.5",
                    text("Ein Tornado trifft", 250, 92, "white"), text("die Vorstadt", 370, 92, "0xFFD21A")])
os.makedirs("video", exist_ok=True)
subprocess.run([FFMPEG, "-v", "error", "-y", "-framerate", str(FPS), "-i", "bilder/%05d.jpg", "-i", "ton.wav",
                "-vf", filter_, "-af", "loudnorm=I=-14:TP=-1.5", "-c:v", "libx264", "-preset", "slow", "-crf", "19",
                "-maxrate", "11M", "-bufsize", "22M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
                "-t", str(DAUER), "-movflags", "+faststart", "video/video.mp4"], check=True)
