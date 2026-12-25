"""Hält die Nische fest und warnt, wenn ihr Trend nachlässt."""
import datetime as dt
import json
import os
import statistics

NISCHE = "Physik- und Kugel-Simulationen"
DATEI = "daten/nische.json"


def zahl(wert):
    """Macht aus "652.7K" oder 1200 eine Zahl."""
    text = str(wert or "0").strip().upper().replace(",", "")
    faktor = {"K": 1e3, "M": 1e6, "B": 1e9}.get(text[-1], 1)
    try:
        return float(text.rstrip("KMB")) * faktor
    except ValueError:
        return 0


def bewerte(videos, verlauf, heute):
    """Ergänzt den Verlauf um die Messung von heute und gibt (Verlauf, Warnung) zurück."""
    # nur Vorbilder zur Nische zählen
    woerter = ("kugel", "ball", "physik", "simulation", "murmel", "marble", "ring")
    passend = [v for v in videos if any(w in f"{v.get('art', '')} {v.get('idee', '')} {v.get('titel', '')}".lower() for w in woerter)]
    aufrufe = [n for n in (zahl(v.get("aufrufe")) for v in passend) if n]
    if len(aufrufe) >= 5:
        verlauf = [e for e in verlauf if e["datum"] != heute]
        verlauf.append({"datum": heute, "videos": len(aufrufe), "median": int(statistics.median(aufrufe))})
    verlauf = verlauf[-60:]
    warnung = ""
    if len(verlauf) >= 10:
        jetzt = statistics.median(e["median"] for e in verlauf[-5:])
        frueher = max(statistics.median(e["median"] for e in verlauf[i:i + 5]) for i in range(len(verlauf) - 9))
        if jetzt < frueher * .5:
            warnung = (f"Der Trend „{NISCHE}“ lässt nach: Die Vorbilder holen zurzeit "
                       f"{100 - round(100 * jetzt / frueher)} % weniger Aufrufe als früher.")
    return verlauf, warnung


def main():
    stand = {"nische": NISCHE, "seit": dt.date.today().isoformat(), "verlauf": []}
    if os.path.exists(DATEI):
        with open(DATEI, encoding="utf-8") as datei:
            stand = json.load(datei)
    with open("daten/auswahl.json", encoding="utf-8") as datei:
        videos = json.load(datei)
    videos = videos if isinstance(videos, list) else videos.get("videos", [])
    stand["verlauf"], stand["warnung"] = bewerte(videos, stand["verlauf"], dt.date.today().isoformat())
    with open(DATEI, "w", encoding="utf-8") as datei:
        json.dump(stand, datei, ensure_ascii=False, indent=2)
    print(stand["nische"], stand["warnung"] or "Trend stabil", stand["verlauf"][-1:])


if __name__ == "__main__":
    main()
