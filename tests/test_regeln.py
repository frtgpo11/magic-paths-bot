"""Tests für bot/regeln.py (PROJ-19). Aufruf: python -m unittest discover tests"""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bot"))
import regeln  # noqa: E402


def ts(text):
    """'2026-12-11 14:20' als UTC -> Unix-Zeit"""
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())


def stand(name, craft, bereit, st, aus=False, zusatz=""):
    return {"name": name, "craft": craft, "bereitAb": bereit, "stand": st, "aus": aus, "zusatz": zusatz}


def eingang(pc, hochgeladen, *staende):
    return {"pc": pc, "hochgeladen": hochgeladen, "staende": list(staende)}


def nur_sammeltag_erledigt(jetzt):
    z = regeln.leerer_zustand()
    z["sammelTag"] = regeln.deutsche_zeit(jetzt).strftime("%Y-%m-%d")
    return z


class DeutscheZeit(unittest.TestCase):
    def test_winter_und_sommer(self):
        self.assertEqual(regeln.uhrzeit(ts("2026-12-11 13:20")), "14:20")
        self.assertEqual(regeln.uhrzeit(ts("2026-07-01 13:20")), "15:20")

    def test_umstellung(self):
        # 2026: Sommerzeit ab 29.03. 01:00 UTC, bis 25.10. 01:00 UTC
        self.assertEqual(regeln.uhrzeit(ts("2026-03-29 00:59")), "01:59")
        self.assertEqual(regeln.uhrzeit(ts("2026-03-29 01:00")), "03:00")
        self.assertEqual(regeln.uhrzeit(ts("2026-10-25 00:59")), "02:59")
        self.assertEqual(regeln.uhrzeit(ts("2026-10-25 01:00")), "02:00")

    def test_nachtruhe(self):
        self.assertFalse(regeln.nachtruhe(ts("2026-12-11 00:59")))  # 01:59
        self.assertTrue(regeln.nachtruhe(ts("2026-12-11 01:00")))   # 02:00
        self.assertTrue(regeln.nachtruhe(ts("2026-12-11 08:59")))   # 09:59
        self.assertFalse(regeln.nachtruhe(ts("2026-12-11 09:00")))  # 10:00
        self.assertTrue(regeln.nachtruhe(ts("2026-07-01 07:59")))   # 09:59 Sommerzeit


class Zusammenfuehren(unittest.TestCase):
    def test_neuester_stand_gewinnt_egal_von_welchem_pc(self):
        a = eingang("A", 100, stand("Galadriel Opens", "M", 500, 200))
        b = eingang("B", 50, stand("galadriel opens", "M", 900, 300))
        alt = eingang("C", 999, stand("Galadriel Opens", "M", 400, 100))
        alle = regeln.zusammenfuehren([a, b, alt])
        self.assertEqual(alle["galadriel opens|M"]["bereitAb"], 900)

    def test_kaputte_eintraege_werden_ignoriert(self):
        e = eingang("A", 1, {"name": "X", "craft": "Q", "bereitAb": 1, "stand": 1}, {"name": "Y"}, "quatsch",
                    stand("Gut Name", "T", 5, 5, zusatz="Arkanit"))
        self.assertEqual(list(regeln.zusammenfuehren([e])), ["gut name|T"])

    def test_einzelner_eintrag_als_objekt(self):
        e = {"pc": "A", "hochgeladen": 1, "staende": stand("Ein Name", "M", 5, 5)}
        self.assertEqual(len(regeln.zusammenfuehren([e])), 1)


class Meldungen(unittest.TestCase):
    def setUp(self):
        self.jetzt = ts("2026-12-11 13:30")  # 14:30 deutsche Zeit
        self.bereit = ts("2026-12-11 13:20")
        self.e = [eingang("A", self.jetzt - 600, stand("Galadriel Opens", "M", self.bereit, 1000))]

    def test_erste_meldung_mit_text_und_knopf(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        akt = regeln.pruefen(self.jetzt, self.e, z)
        self.assertEqual([a["art"] for a in akt], ["meldung"])
        text, knoepfe = regeln.nachricht(akt[0])
        self.assertEqual(text, "<b>Mondstoff bereit:</b> Galadriel Opens (seit 14:20)")
        self.assertEqual(knoepfe[0]["text"], "Gecraftet")
        self.assertEqual(regeln.klick_lesen(knoepfe[0]["callback_data"]), ("galadriel opens|M", 1000))

    def test_noch_nicht_bereit_abgewaehlt_nicht_gemeldet(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        e = [eingang("A", self.jetzt, stand("Spaet Name", "M", self.jetzt + 60, 1),
                     stand("Aus Name", "M", self.bereit, 1, aus=True))]
        self.assertEqual(regeln.pruefen(self.jetzt, e, z), [])

    def test_erinnerung_erst_nach_2_stunden(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        regeln.vermerken(z, regeln.pruefen(self.jetzt, self.e, z)[0], self.jetzt, 77)
        self.assertEqual(regeln.pruefen(self.jetzt + 3600, self.e, z), [])
        akt = regeln.pruefen(self.jetzt + 2 * 3600, self.e, z)
        self.assertEqual([a["art"] for a in akt], ["erinnerung"])
        self.assertTrue(regeln.nachricht(akt[0])[0].startswith("Erinnerung – <b>Mondstoff bereit:</b>"))

    def test_nicht_gesendet_wird_nachgeholt(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        regeln.pruefen(self.jetzt, self.e, z)  # Senden schlug fehl: nichts vermerkt
        self.assertEqual([a["art"] for a in regeln.pruefen(self.jetzt + 900, self.e, z)], ["meldung"])

    def test_gecraftet_stoppt_bis_zum_neuen_stand(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        regeln.vermerken(z, regeln.pruefen(self.jetzt, self.e, z)[0], self.jetzt, 77)
        self.assertTrue(regeln.gecraftet_vermerken(z, "galadriel opens|M", 1000, "Olaf"))
        self.assertFalse(regeln.gecraftet_vermerken(z, "galadriel opens|M", 1000, "Bob"), "doppelt")
        self.assertEqual(regeln.pruefen(self.jetzt + 3 * 3600, self.e, z), [])
        # neuer Stand: wieder auf Wartezeit, danach wieder bereit -> neue erste Meldung
        neu_bereit = self.jetzt + 5 * 3600
        e2 = [eingang("B", self.jetzt + 3600, stand("Galadriel Opens", "M", neu_bereit, 2000))]
        self.assertEqual(regeln.pruefen(self.jetzt + 4 * 3600, e2, z), [])
        self.assertEqual([a["art"] for a in regeln.pruefen(neu_bereit + 60, e2, z)], ["meldung"])

    def test_alter_klick_hebt_neueren_nicht_auf(self):
        z = regeln.leerer_zustand()
        regeln.gecraftet_vermerken(z, "a b|M", 2000, "X")
        self.assertFalse(regeln.gecraftet_vermerken(z, "a b|M", 1000, "Y"))
        self.assertEqual(z["crafts"]["a b|M"]["gecraftetStand"], 2000)

    def test_abgehakte_nachricht_ohne_knopf(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        akt = regeln.pruefen(self.jetzt, self.e, z)[0]
        regeln.vermerken(z, akt, self.jetzt, 77)
        regeln.gecraftet_vermerken(z, "galadriel opens|M", 1000, "Olaf")
        text, knoepfe = regeln.nachricht(regeln.aktion_aus_nachricht(z["nachrichten"]["77"]), z)
        self.assertTrue(text.endswith("✔ gecraftet (Olaf)"))
        self.assertEqual(knoepfe, [])

    def test_mehrere_bekommen_eigene_meldungen(self):
        z = nur_sammeltag_erledigt(self.jetzt)
        e = [eingang("A", self.jetzt, stand("A Name", "M", self.bereit, 1),
                     stand("B Name", "T", self.bereit, 1, zusatz="Arkanit"))]
        akt = regeln.pruefen(self.jetzt, e, z)
        self.assertEqual(len(akt), 2)
        self.assertIn("<b>Transmutation (Arkanit) bereit:</b> B Name", regeln.nachricht(akt[1])[0])


class Nachtruhe(unittest.TestCase):
    def test_nachts_nichts_morgens_sammelmeldung(self):
        nacht = ts("2026-12-11 03:00")  # 04:00
        e = [eingang("A", nacht, stand("A Name", "M", ts("2026-12-11 02:00"), 1),
                     stand("B Name", "T", ts("2026-12-11 08:30"), 1),
                     stand("C Name", "M", ts("2026-12-12 08:30"), 1))]
        z = regeln.leerer_zustand()
        z["sammelTag"] = "2026-12-10"
        self.assertEqual(regeln.pruefen(nacht, e, z), [])
        morgen = ts("2026-12-11 09:05")  # 10:05
        akt = regeln.pruefen(morgen, e, z)
        self.assertEqual([a["art"] for a in akt], ["sammel"])
        text, knoepfe = regeln.nachricht(akt[0])
        self.assertEqual(len(knoepfe), 2)
        self.assertIn("A Name", text)
        self.assertIn("B Name", text)
        self.assertNotIn("C Name", text)
        self.assertEqual(knoepfe[0]["text"], "Gecraftet: A Name (Mondstoff)")
        regeln.vermerken(z, akt[0], morgen, 5)
        self.assertEqual(regeln.pruefen(morgen + 900, e, z), [], "nur einmal am Tag, danach normaler Takt")
        self.assertEqual([a["art"] for a in regeln.pruefen(morgen + 2 * 3600, e, z)], ["erinnerung", "erinnerung"])

    def test_sammelmeldung_ohne_gecraftete(self):
        morgen = ts("2026-12-11 09:05")
        e = [eingang("A", morgen, stand("A Name", "M", morgen - 7200, 1))]
        z = regeln.leerer_zustand()
        regeln.gecraftet_vermerken(z, "a name|M", 1, "X")
        akt = regeln.pruefen(morgen, e, z)
        self.assertEqual(akt[0]["art"], "sammel")
        self.assertEqual(akt[0]["eintraege"], [])


class Warnung(unittest.TestCase):
    def test_einmal_nach_einem_tag_dann_erst_nach_neuem_hochladen(self):
        hoch = ts("2026-12-10 12:00")
        e = [eingang("A", hoch)]
        z = nur_sammeltag_erledigt(ts("2026-12-11 12:00"))
        self.assertEqual(regeln.pruefen(hoch + 23 * 3600, e, z), [])
        akt = regeln.pruefen(hoch + 24 * 3600, e, z)
        self.assertEqual([a["art"] for a in akt], ["warnung"])
        self.assertEqual(regeln.nachricht(akt[0])[0], regeln.WARNTEXT)
        regeln.vermerken(z, akt[0], hoch + 24 * 3600)
        self.assertEqual(regeln.pruefen(hoch + 30 * 3600, e, z), [])
        neu = [eingang("A", hoch + 30 * 3600)]
        z["sammelTag"] = "2026-12-12"
        self.assertEqual(regeln.pruefen(hoch + 53 * 3600, neu, z), [])
        self.assertEqual([a["art"] for a in regeln.pruefen(hoch + 54 * 3600, neu, z)], ["warnung"])

    def test_nicht_in_der_nacht(self):
        hoch = ts("2026-12-10 03:00")
        z = regeln.leerer_zustand()
        self.assertEqual(regeln.pruefen(ts("2026-12-11 04:00"), [eingang("A", hoch)], z), [])


if __name__ == "__main__":
    unittest.main()
