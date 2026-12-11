"""Reine Rechenlogik des Bots (PROJ-19): zusammenführen und entscheiden, was zu senden ist.

Spricht weder mit Telegram noch mit Dateien. Alle Zeiten sind Unix-Sekunden (UTC),
so wie das Add-on sie speichert (GetServerTime).
"""
from datetime import datetime, timedelta, timezone

TITEL = {"M": "Mondstoff", "T": "Transmutation"}

NACHT_VON, NACHT_BIS = 2, 10          # Nachtruhe in deutscher Zeit
TAKT = 2 * 3600                       # Erinnerung alle 2 Stunden
SPIELRAUM = 10 * 60                   # Prüfläufe kommen unpünktlich: so viel früher darf erinnert werden
WARNUNG_NACH = 24 * 3600
AUFRAEUMEN_NACH = 3 * 24 * 3600       # alte Nachrichten im Zustand vergessen

WARNTEXT = "Seit 1 Tag keine neuen Cooldown-Daten, Meldungen können falsch sein."


# ---------- deutsche Zeit (ohne Zusatzbibliothek) ----------

def _letzter_sonntag(jahr, monat):
    tag = datetime(jahr, monat + 1, 1) - timedelta(days=1) if monat < 12 else datetime(jahr, 12, 31)
    return tag - timedelta(days=(tag.weekday() + 1) % 7)


def deutsche_zeit(ts):
    """Unix-Zeit -> datetime in deutscher Zeit (MEZ/MESZ, EU-Regel: letzter Sonntag März/Oktober 1 Uhr UTC)."""
    utc = datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
    sommer_ab = _letzter_sonntag(utc.year, 3).replace(hour=1)
    sommer_bis = _letzter_sonntag(utc.year, 10).replace(hour=1)
    versatz = 2 if sommer_ab <= utc < sommer_bis else 1
    return utc + timedelta(hours=versatz)


def nachtruhe(ts):
    return NACHT_VON <= deutsche_zeit(ts).hour < NACHT_BIS


def uhrzeit(ts):
    return deutsche_zeit(ts).strftime("%H:%M")


# ---------- Zusammenführen ----------

def schluessel(name, craft):
    return f"{name.strip().lower()}|{craft}"


def _gueltig(e):
    try:
        return (isinstance(e.get("name"), str) and e["name"].strip() and e.get("craft") in TITEL
                and int(e["bereitAb"]) > 0 and int(e["stand"]) > 0)
    except (KeyError, TypeError, ValueError):
        return False


def zusammenfuehren(eingaenge):
    """eingaenge: Liste von {pc, hochgeladen, staende: [...]}. Je Charakter und Craft gewinnt der neueste Stand."""
    alle = {}
    for eingang in eingaenge:
        staende = eingang.get("staende") or []
        if isinstance(staende, dict):  # ein einzelner Eintrag
            staende = [staende]
        for e in staende:
            if not isinstance(e, dict) or not _gueltig(e):
                continue
            e = {"name": e["name"].strip(), "craft": e["craft"], "bereitAb": int(e["bereitAb"]),
                 "stand": int(e["stand"]), "aus": bool(e.get("aus")), "zusatz": str(e.get("zusatz") or "")}
            k = schluessel(e["name"], e["craft"])
            alt = alle.get(k)
            if alt is None or e["stand"] > alt["stand"]:
                alle[k] = e
    return alle


def letztes_hochladen(eingaenge):
    zeiten = [int(e.get("hochgeladen") or 0) for e in eingaenge]
    return max(zeiten) if zeiten else 0


# ---------- Zustand ----------

def leerer_zustand():
    return {"crafts": {}, "nachrichten": {}, "sammelTag": "", "gewarntFuer": 0, "telegramOffset": 0}


def zustand_vervollstaendigen(z):
    basis = leerer_zustand()
    basis.update(z or {})
    return basis


def gecraftet_vermerken(zustand, k, stand, von):
    """Klick auf „Gecraftet“. Gibt False zurück, wenn der Klick zu einem alten Stand gehört oder doppelt ist."""
    c = zustand["crafts"].setdefault(k, {})
    if int(c.get("gecraftetStand") or 0) >= stand:
        return False
    c["gecraftetStand"] = stand
    c["gecraftetVon"] = von
    return True


def _ist_gecraftet(zustand, k, e):
    return zustand["crafts"].get(k, {}).get("gecraftetStand") == e["stand"]


# ---------- Was ist zu senden? ----------

def zeile(e):
    was = TITEL[e["craft"]] + (f" ({e['zusatz']})" if e["zusatz"] else "")
    return was, e["name"]


def pruefen(jetzt, eingaenge, zustand):
    """Gibt die Liste der Aktionen zurück. Eine Aktion: {art, eintraege: [(schluessel, eintrag)]}.
    art: meldung, erinnerung, sammel, warnung. Der Zustand wird hier NICHT verändert:
    das macht vermerken() erst nach erfolgreichem Senden."""
    if nachtruhe(jetzt):
        return []
    alle = zusammenfuehren(eingaenge)
    bereit = sorted(((k, e) for k, e in alle.items()
                     if not e["aus"] and e["bereitAb"] <= jetzt and not _ist_gecraftet(zustand, k, e)),
                    key=lambda ke: (ke[1]["bereitAb"], ke[0]))
    aktionen = []

    heute = deutsche_zeit(jetzt).strftime("%Y-%m-%d")
    if deutsche_zeit(jetzt).hour >= NACHT_BIS and zustand.get("sammelTag") != heute:
        aktionen.append({"art": "sammel", "eintraege": bereit, "tag": heute})
    else:
        for k, e in bereit:
            c = zustand["crafts"].get(k, {})
            if c.get("gemeldetFuer") != e["bereitAb"]:
                aktionen.append({"art": "meldung", "eintraege": [(k, e)]})
            elif jetzt - int(c.get("gemeldet") or 0) >= TAKT - SPIELRAUM:
                aktionen.append({"art": "erinnerung", "eintraege": [(k, e)]})

    letztes = letztes_hochladen(eingaenge)
    if letztes and jetzt - letztes >= WARNUNG_NACH and zustand.get("gewarntFuer") != letztes:
        aktionen.append({"art": "warnung", "eintraege": [], "fuer": letztes})
    return aktionen


def vermerken(zustand, aktion, jetzt, nachricht_id=None):
    """Nach erfolgreichem Senden: Zustand fortschreiben."""
    art = aktion["art"]
    if art == "warnung":
        zustand["gewarntFuer"] = aktion["fuer"]
        return
    if art == "sammel":
        zustand["sammelTag"] = aktion["tag"]
    for k, e in aktion["eintraege"]:
        c = zustand["crafts"].setdefault(k, {})
        c["gemeldet"] = jetzt
        c["gemeldetFuer"] = e["bereitAb"]
    if nachricht_id is not None and aktion["eintraege"]:
        zustand["nachrichten"][str(nachricht_id)] = {
            "art": art, "zeit": jetzt,
            "eintraege": [{"k": k, "stand": e["stand"], "name": e["name"], "craft": e["craft"],
                           "zusatz": e["zusatz"], "bereitAb": e["bereitAb"]} for k, e in aktion["eintraege"]],
        }


def aufraeumen(zustand, jetzt):
    for nid in [n for n, m in zustand["nachrichten"].items() if jetzt - int(m.get("zeit") or 0) > AUFRAEUMEN_NACH]:
        del zustand["nachrichten"][nid]


# ---------- Texte (Telegram, HTML) ----------

def _html(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def nachricht(aktion, zustand=None):
    """Text und Knöpfe einer Nachricht. Knopf-Daten: g:<stand>:<schluessel>.
    Bei bekannten Klicks (zustand) wird die Zeile abgehakt und der Knopf entfällt."""
    if aktion["art"] == "warnung":
        return _html(WARNTEXT), []
    zeilen, knoepfe = [], []
    for k, e in aktion["eintraege"]:
        was, name = zeile(e)
        c = (zustand or {}).get("crafts", {}).get(k, {})
        erledigt = c.get("gecraftetStand") == e["stand"]
        vorne = "Erinnerung – " if aktion["art"] == "erinnerung" else ""
        z = f"{vorne}<b>{_html(was)} bereit:</b> {_html(name)} (seit {uhrzeit(e['bereitAb'])})"
        if erledigt:
            z += f" ✔ gecraftet ({_html(c.get('gecraftetVon') or '?')})"
        else:
            beschriftung = "Gecraftet" if len(aktion["eintraege"]) == 1 else f"Gecraftet: {name} ({TITEL[e['craft']]})"
            knoepfe.append({"text": beschriftung, "callback_data": f"g:{e['stand']}:{k}"[:64]})
        zeilen.append(z)
    return "\n".join(zeilen), knoepfe


def aktion_aus_nachricht(gespeichert):
    """Aus dem gespeicherten Eintrag einer Nachricht wieder eine Aktion bauen (zum Bearbeiten nach einem Klick)."""
    eintraege = [(x["k"], {"name": x["name"], "craft": x["craft"], "zusatz": x["zusatz"],
                           "bereitAb": x["bereitAb"], "stand": x["stand"]}) for x in gespeichert["eintraege"]]
    return {"art": gespeichert["art"], "eintraege": eintraege}


def klick_lesen(daten):
    """g:<stand>:<schluessel> -> (schluessel, stand) oder None."""
    if not isinstance(daten, str) or not daten.startswith("g:"):
        return None
    teile = daten.split(":", 2)
    if len(teile) != 3 or not teile[1].isdigit() or "|" not in teile[2]:
        return None
    return teile[2], int(teile[1])
