"""Setzt die Einzelbilder zum Video zusammen und erzeugt Motor- und Krachgeräusche."""
import subprocess
import wave

import numpy as np

FPS, HZ, DAUER, V, START = 30, 44100, 8, 13.0, -8.0
ORTE = [-1 + 9 * i for i in range(12)]
SCHRIFT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

rng = np.random.default_rng(3)
t = np.arange(HZ * DAUER) / HZ
spur = .09 * np.sign(np.sin(2 * np.pi * np.cumsum(70 + 8 * np.sin(t * 3)) / HZ)) + .05 * np.sin(2 * np.pi * 140 * t)
spur = np.convolve(spur, np.ones(20) / 20, mode="same")
zeiten = [(y - START - 2.2) / V for y in ORTE]  # Auftreffen der Fahrzeugfront
for z in zeiten:
    n = int(HZ * .8)
    x = np.arange(n) / HZ
    krach = rng.uniform(-1, 1, n) * np.exp(-x * 7) * .55 + np.sin(2 * np.pi * 55 * x) * np.exp(-x * 9) * .7
    for _ in range(14):  # nachfallende Trümmer
        a = int(rng.uniform(.05, .6) * HZ)
        m = min(n - a, int(HZ * .09))
        krach[a:a + m] += rng.uniform(-1, 1, m) * np.exp(-np.arange(m) / HZ * 60) * .3
    a = int(max(0, z) * HZ)
    b = min(len(spur), a + n)
    spur[a:b] += krach[:b - a]
with wave.open("ton.wav", "wb") as datei:
    datei.setnchannels(1)
    datei.setsampwidth(2)
    datei.setframerate(HZ)
    datei.writeframes((np.tanh(spur) * 29000).astype("<i2").tobytes())


def text(inhalt, y, groesse, farbe, von=0, bis=99):
    return (f"drawtext=fontfile={SCHRIFT}:text='{inhalt}':fontcolor={farbe}:fontsize={groesse}:borderw=6:"
            f"bordercolor=black:x=(w-tw)/2:y={y}:enable='between(t,{von:.2f},{bis:.2f})'")


filter_ = [text("Wie viele Level schafft er?", 110, 46, "white")]
for i, z in enumerate(zeiten):
    bis = zeiten[i + 1] if i + 1 < len(zeiten) else 99
    filter_.append(text(f"LEVEL {i + 1}", 180, 70, "yellow", max(0, z), bis - .001))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", "bilder/%05d.jpg", "-i", "ton.wav",
                "-vf", ",".join(filter_) + ",scale=1080:1920:flags=lanczos", "-af", "loudnorm=I=-14:TP=-1.5",
                "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100",
                "-shortest", "probe.mp4"], check=True)
