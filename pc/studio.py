"""Erstellt das Video auf dem eigenen PC (läuft in Blender) und meldet den Stand an KI-Buero.html (status.js).

Abbrechen ist jederzeit erlaubt: fertige Bilder bleiben liegen, beim nächsten Start geht es dort weiter.
"""
import json
import os
import runpy
import shutil
import sys
import time
import traceback
from pathlib import Path

HIER = Path(__file__).resolve().parent          # .../KI-Studio/programm
STUDIO = HIER.parent
ARBEIT = STUDIO / "arbeit" / "tornado"
BILD = ARBEIT / "bilder"
VIDEOS = STUDIO / "videos"
for ordner in (BILD, VIDEOS):
    ordner.mkdir(parents=True, exist_ok=True)

INFO = json.loads((HIER / "tornado.json").read_text(encoding="utf-8"))
stand = {"titel": "Tornado-Video", "phase": "start", "fertig": 0, "alle": 3900, "proBild": None,
         "rest": None, "start": time.time(), "karte": "", "protokoll": []}


def videos():
    return [{"datei": "videos/" + f.name, "titel": INFO["titel"], "zeit": f.stat().st_mtime,
             "text": "\n\n".join([INFO["titel"], INFO["beschreibung"], " ".join(INFO["hashtags"])])}
            for f in sorted(VIDEOS.glob("*.mp4"), reverse=True)]


def melde(zeile=None, **neu):
    stand.update(neu)
    if zeile:
        print(zeile, flush=True)
        stand["protokoll"] = (stand["protokoll"] + [time.strftime("%H:%M ") + zeile])[-8:]
    inhalt = "window.STUDIO=" + json.dumps({**stand, "zeit": time.time(), "videos": videos()}) + ";"
    neu_datei = STUDIO / "status.tmp"
    neu_datei.write_text(inhalt, encoding="utf-8")
    try:
        os.replace(neu_datei, STUDIO / "status.js")
    except OSError:  # Windows: Datei wird gerade gelesen, nächstes Mal wieder
        pass


def grafikkarte(bpy, cy):
    try:
        einst = bpy.context.preferences.addons["cycles"].preferences
        for art in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                einst.compute_device_type = art
                einst.get_devices()
            except (TypeError, ValueError):
                continue
            karten = [d for d in einst.devices if d.type == art]
            if karten:
                for d in einst.devices:
                    d.use = d.type == art
                cy.device = "GPU"
                return f"{karten[0].name} ({art})"
    except Exception as fehler:  # ohne Grafikkarte trotzdem weiter
        print("Grafikkarte:", fehler)
    return "keine gefunden, rechnet auf dem Prozessor (sehr langsam)"


def werkzeug_ffmpeg():
    gefunden = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if gefunden:
        return gefunden
    pakete = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    treffer = sorted(pakete.glob("Gyan.FFmpeg*/**/ffmpeg.exe"))
    if treffer:
        return str(treffer[-1])
    raise RuntimeError("ffmpeg fehlt. Bitte zuerst 1_EINRICHTEN starten.")


def haupt():
    if os.name == "nt":  # PC soll beim Rechnen nicht einschlafen
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        haupt.sperre = k32.CreateMutexW(None, False, "KI-Studio-rechnet")
        if ctypes.get_last_error() == 183:  # läuft schon in einem anderen Fenster
            print("Das Studio rechnet schon.")
            return
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    if list(VIDEOS.glob("*-tornado.mp4")):
        alle = int(os.environ.get("BILDER", 3900))
        melde("Tornado-Video ist schon fertig", phase="fertig", fertig=alle, alle=alle)
        return
    if os.environ.get("NUR_WEITER") and not any(BILD.glob("0*.jpg")):
        return  # nach dem Einschalten nur Angefangenes fortsetzen
    melde("Studio gestartet")
    ffmpeg = werkzeug_ffmpeg()
    sys.path.insert(0, str(HIER))
    import bpy
    import tornado as T

    karte = grafikkarte(bpy, T.cy)
    T.R.use_persistent_data = True
    prozent = int(os.environ.get("PROZENT", "100"))
    T.R.resolution_percentage = prozent
    alle = int(os.environ.get("BILDER", T.BILDER))  # nur zum Testen kleiner
    da = {f for f in range(1, alle + 1) if (BILD / f"{f:05d}.jpg").exists()}
    melde(f"Grafikkarte: {karte}", karte=karte, alle=alle, fertig=len(da), phase="rendern")

    ereignisse, fenster, zeiten = [], {}, []
    for k in range(-120, 0):
        T.schritt(k / T.FPS, 1 / T.FPS, ereignisse)
    fenster[1] = T.bildzustand()
    for f in range(1, alle + 1):
        if f < T.BILDER:  # ein Bild vorausrechnen (für die Bewegungsunschärfe)
            T.schritt(f / T.FPS, 1 / T.FPS, ereignisse)
            fenster[f + 1] = T.bildzustand()
        fenster.pop(f - 2, None)
        ziel = BILD / f"{f:05d}.jpg"
        if f in da:
            continue
        t0 = time.time()
        T.stelle(f, fenster)
        halb = BILD / "teil.jpg"
        T.R.filepath = str(halb)
        bpy.ops.render.render(write_still=True)
        os.replace(halb, ziel)  # nie halbe Bilder liegen lassen
        zeiten = (zeiten + [time.time() - t0])[-30:]
        da.add(f)
        je = sum(zeiten) / len(zeiten)
        melde(f"Bild {f} von {alle}" if len(da) % 100 == 1 else None,
              fertig=len(da), proBild=je, rest=je * (alle - len(da)))
        print(f"Bild {len(da)}/{alle}  {je:.1f} s pro Bild  noch ca. {je * (alle - len(da)) / 3600:.1f} Std", flush=True)

    (BILD / "ereignisse.json").write_text(json.dumps(
        {"treffer": ereignisse, "blitze": T.BLITZE, "dauer": T.DAUER if alle == T.BILDER else max(1, alle // T.FPS),
         "fps": T.FPS}), encoding="utf-8")
    melde("Ton erzeugen und Video schneiden", phase="schnitt", rest=None)
    os.environ["FFMPEG"] = ffmpeg
    if os.name == "nt":
        os.environ["SCHRIFT"] = "C\\:/Windows/Fonts/arialbd.ttf"
    os.chdir(ARBEIT)
    runpy.run_path(str(HIER / "tornado_schnitt.py"), run_name="__main__")
    name = time.strftime("%Y-%m-%d-%H%M") + "-tornado.mp4"
    shutil.move(str(ARBEIT / "video" / "video.mp4"), str(VIDEOS / name))
    melde(f"Fertig: videos/{name}", phase="fertig")


try:
    haupt()
except KeyboardInterrupt:
    melde("Angehalten", phase="pause")
except Exception as fehler:
    traceback.print_exc()
    melde(f"Fehler: {fehler}"[:200], phase="fehler")
    sys.exit(1)
