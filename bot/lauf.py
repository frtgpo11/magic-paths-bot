"""Ein Prüflauf (PROJ-19): Klicks abholen -> Regeln -> senden -> Zustand speichern.

Aufruf:  python bot/lauf.py            (braucht TELEGRAM_TOKEN und TELEGRAM_CHAT)
         python bot/lauf.py --probe    (sendet nichts, zeigt nur, was gesendet würde)
"""
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import regeln  # noqa: E402
from telegram import Telegram, TelegramFehler  # noqa: E402

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EINGANG = os.path.join(WURZEL, "daten", "eingang")
ZUSTAND = os.path.join(WURZEL, "daten", "zustand.json")


def json_lesen(pfad):
    with open(pfad, encoding="utf-8-sig") as f:
        return json.load(f)


def eingaenge_lesen():
    liste = []
    for pfad in sorted(glob.glob(os.path.join(EINGANG, "*.json"))):
        try:
            daten = json_lesen(pfad)
            if isinstance(daten, dict):
                liste.append(daten)
        except (OSError, ValueError) as fehler:
            print(f"Übersprungen (nicht lesbar): {os.path.basename(pfad)}: {fehler}")
    return liste


def zustand_lesen():
    if not os.path.exists(ZUSTAND):
        return regeln.leerer_zustand()
    return regeln.zustand_vervollstaendigen(json_lesen(ZUSTAND))


def zustand_schreiben(zustand):
    os.makedirs(os.path.dirname(ZUSTAND), exist_ok=True)
    text = json.dumps(zustand, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    alt = open(ZUSTAND, encoding="utf-8").read() if os.path.exists(ZUSTAND) else None
    if text != alt:
        with open(ZUSTAND, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("Zustand gespeichert.")


def klicks_verarbeiten(tg, zustand):
    tg.diagnose()
    try:
        klicks, offset = tg.klicks(int(zustand.get("telegramOffset") or 0))
    except TelegramFehler as fehler:
        print(f"Klicks nicht abgeholt: {fehler}")
        return
    zustand["telegramOffset"] = offset
    for klick in klicks:
        gelesen = regeln.klick_lesen(klick["daten"])
        if not gelesen:
            continue
        k, stand = gelesen
        neu = regeln.gecraftet_vermerken(zustand, k, stand, klick["von"])
        tg.klick_beantworten(klick["id"], "Gecraftet vermerkt" if neu else "War schon vermerkt")
        gespeichert = zustand["nachrichten"].get(str(klick["nachricht"]))
        if gespeichert:
            text, knoepfe = regeln.nachricht(regeln.aktion_aus_nachricht(gespeichert), zustand)
            try:
                tg.bearbeiten(klick["nachricht"], text, knoepfe)
            except TelegramFehler as fehler:
                print(f"Nachricht nicht abgehakt: {fehler}")
        print(f"Gecraftet: {k} (Stand {stand}) von {klick['von']}")


def main():
    probe = "--probe" in sys.argv
    jetzt = int(time.time())
    zustand = zustand_lesen()
    tg = None
    if not probe:
        token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT")
        if not token or not chat:
            print("TELEGRAM_TOKEN oder TELEGRAM_CHAT fehlt (GitHub Secrets). Noch nicht eingerichtet, nichts zu tun.")
            return 0
        tg = Telegram(token, chat)
        if os.environ.get("TESTNACHRICHT") == "true":
            try:
                tg.senden("Magic Paths: Bot ist verbunden. ✔", [])
                print("Testnachricht gesendet.")
            except TelegramFehler as fehler:
                print(f"Testnachricht NICHT gesendet: {fehler}")
                return 1
        klicks_verarbeiten(tg, zustand)

    eingaenge = eingaenge_lesen()
    for aktion in regeln.pruefen(jetzt, eingaenge, zustand):
        if aktion["art"] == "sammel" and not aktion["eintraege"]:
            regeln.vermerken(zustand, aktion, jetzt)  # nichts bereit: der Tag ist trotzdem erledigt
            continue
        text, knoepfe = regeln.nachricht(aktion)
        if probe:
            print(f"[{aktion['art']}] {text}  Knöpfe: {[k['text'] for k in knoepfe]}")
            continue
        try:
            nid = tg.senden(text, knoepfe)
        except TelegramFehler as fehler:
            print(f"Nicht gesendet, nächster Lauf versucht es erneut: {fehler}")
            continue
        regeln.vermerken(zustand, aktion, jetzt, nid)
        print(f"Gesendet [{aktion['art']}]: {text}")

    if not probe:
        regeln.aufraeumen(zustand, jetzt)
        zustand_schreiben(zustand)
    return 0


if __name__ == "__main__":
    sys.exit(main())
