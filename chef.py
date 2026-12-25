"""Chef Timo: prüft die Arbeit, lässt Schwaches neu machen und startet Fehlgeschlagenes einmal neu."""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

LOG = "daten/chef.json"
NOTE = """Du bist der strenge Chef eines Studios für animierte Kurzvideos. Das Skript ist nur Material.
Bewerte es von 1 bis 10: Packt der erste Satz in zwei Sekunden? Sind die Sätze kurz und lebendig? Passiert in jeder
Szene sichtbar etwas, das man als Animation oder Simulation bauen kann? Gibt es zweifelhafte Fakten oder Längen?
Antworte als JSON: {"note": int, "kritik": str}. "kritik" sind höchstens zwei deutsche Sätze, was besser werden muss."""


def lies_log():
    if os.path.exists(LOG):
        with open(LOG, encoding="utf-8") as datei:
            return json.load(datei)
    return []


def schelle(wer, grund, aktion, kritik=""):
    """Hält eine Rüge fest. Das Büro zeigt sie, das Skript liest die Kritik beim nächsten Mal."""
    eintraege = lies_log() + [{"zeit": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "wer": wer, "grund": grund, "aktion": aktion, "kritik": kritik}]
    os.makedirs("daten", exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as datei:
        json.dump(eintraege[-30:], datei, ensure_ascii=False, indent=2)
    print(f"Timo an {wer}: {grund} -> {aktion}")


def neuestes_skript():
    return sorted(glob.glob("skripte/*.json"))[-1]


def bewerte(skript):
    with open(neuestes_skript(), encoding="utf-8") as datei:
        ergebnis = skript.frage_ki(NOTE + "\n\nSKRIPT:\n" + datei.read(), skript.MODELL)
    return int(ergebnis["note"]), str(ergebnis["kritik"])


def pruefe_skript():
    import skript
    note, kritik = bewerte(skript)
    print(f"Note {note}: {kritik}")
    if note >= 8:
        return
    schelle("Autorin", f"Skript nur Note {note} von 10. {kritik}", "Skript muss neu geschrieben werden", kritik)
    name = neuestes_skript()
    sicherung = tempfile.mkdtemp()
    for datei in (name, name[:-4] + "md"):
        shutil.copy(datei, sicherung)
    try:
        skript.main()
        neu = bewerte(skript)[0]
    except (Exception, SystemExit) as fehler:
        neu = 0
        print("Neuer Versuch misslungen:", fehler)
    if neu <= note:
        for datei in (name, name[:-4] + "md"):
            shutil.copy(os.path.join(sicherung, os.path.basename(datei)), datei)
        schelle("Autorin", "Neue Fassung war nicht besser.", "Erste Fassung wird verwendet")


def pruefe_video():
    dauer = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                           "-of", "csv=p=0", "video/video.mp4"]))
    if not 62 <= dauer <= 110:
        schelle("Cutterin", f"Video ist {dauer:.0f} Sekunden lang, erlaubt sind 62 bis 110.",
                "Nächstes Skript muss passender sein", "Halte den Sprechtext bei 160 bis 185 Wörtern.")


def fehler():
    repo, lauf = os.environ["GITHUB_REPOSITORY"], os.environ["LAUF"]
    kopf = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "chef"}
    basis = f"https://api.github.com/repos/{repo}/actions/runs/{lauf}"
    with urllib.request.urlopen(urllib.request.Request(basis + "/jobs", headers=kopf), timeout=30) as antwort:
        jobs = json.loads(antwort.read())["jobs"]
    schritt = next((s["name"] for j in jobs for s in j.get("steps", []) if s["conclusion"] == "failure"), "")
    wer = next((w for datei, w in (("social", "Forscher"), ("recherche", "Forscher"), ("skript", "Autorin"),
                                   ("chef", "Prüfer"), ("video", "Cutterin")) if datei in schritt), "Cutterin")
    nochmal = os.environ.get("VERSUCH") == "1"
    schelle(wer, f"Schritt „{schritt or 'unbekannt'}“ ist fehlgeschlagen.",
            "Sofort noch einmal" if nochmal else "Zweimal gescheitert, Timo braucht Hilfe")
    if nochmal:
        req = urllib.request.Request(basis + "/rerun-failed-jobs", data=b"", headers=kopf, method="POST")
        urllib.request.urlopen(req, timeout=30).close()


if __name__ == "__main__":
    {"skript": pruefe_skript, "video": pruefe_video, "fehler": fehler}[sys.argv[1]]()
