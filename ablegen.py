"""Legt das neue Video im Zweig "ausgabe" ab. Die letzten sieben bleiben erhalten."""
import glob
import json
import os
import shutil
import subprocess
import tempfile
import time

url = f"https://x-access-token:{os.environ['GITHUB_TOKEN']}@github.com/{os.environ['GITHUB_REPOSITORY']}"
alt, neu = tempfile.mkdtemp(), tempfile.mkdtemp()
os.makedirs(neu + "/videos")
if subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "ausgabe", url, alt]).returncode == 0:
    for datei in glob.glob(alt + "/videos/*"):
        shutil.copy(datei, neu + "/videos")
    if os.path.exists(alt + "/video.mp4"):  # erstes Testvideo aus der alten Ablage
        shutil.copy(alt + "/video.mp4", neu + "/videos/2026-12-24-0617.mp4")
os.environ["TZ"] = "Europe/Berlin"
time.tzset()
name = time.strftime("%Y-%m-%d-%H%M")
shutil.copy("video/video.mp4", f"{neu}/videos/{name}.mp4")
with open(sorted(glob.glob("skripte/*.json"))[-1], encoding="utf-8") as datei:
    skript = json.load(datei)
with open(f"{neu}/videos/{name}.json", "w", encoding="utf-8") as datei:
    json.dump({k: skript[k] for k in ("titel", "beschreibung", "hashtags")}, datei, ensure_ascii=False)
for film in sorted(glob.glob(neu + "/videos/*.mp4"))[:-7]:
    os.remove(film)
    if os.path.exists(film[:-3] + "json"):
        os.remove(film[:-3] + "json")
for befehl in (["init", "-q", "-b", "ausgabe"], ["config", "user.name", "ki-video-bot"],
               ["config", "user.email", "bot@users.noreply.github.com"], ["add", "."],
               ["commit", "-qm", "Fertige Videos"], ["push", "-qf", url, "ausgabe"]):
    subprocess.run(["git", "-C", neu] + befehl, check=True)
