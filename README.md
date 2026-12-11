# magic-paths-bot

Meldet in einer Telegram-Gruppe, wenn ein Berufs-Cooldown (Mondstoff, Transmutation) aus dem
Add-on **Magic Paths** bereit ist (Feature PROJ-19). Läuft kostenlos auf GitHub Actions.

## Teile
- `hochladen/`: Hochlade-Programm für die PCs, die mitmachen (wird als ZIP verteilt).
- `daten/eingang/<PC>.json`: Stände je PC (schreibt nur der jeweilige PC).
- `daten/zustand.json`: was schon gemeldet wurde, „Gecraftet“-Klicks, Warnung (schreibt nur der Bot).
- `bot/`: Prüflauf alle 15 Minuten (`regeln.py` = Rechenlogik, `telegram.py`, `lauf.py`).
- `tests/`: `python -m unittest discover tests`

## Einmal einrichten (Olaf)
1. Telegram: bei **@BotFather** einen Bot anlegen (Token merken), Bot in die Gruppe aufnehmen.
   Gruppen-ID herausfinden: eine Nachricht in die Gruppe schreiben, dann
   `https://api.telegram.org/bot<TOKEN>/getUpdates` öffnen, `chat.id` (beginnt mit `-`).
2. GitHub, Repo `magic-paths-bot` → Settings → Secrets and variables → Actions:
   `TELEGRAM_TOKEN` und `TELEGRAM_CHAT` anlegen.
3. Je PC, der mitmacht, einen Zugangsschlüssel: GitHub → Settings → Developer settings →
   Fine-grained tokens → Generate. Repository access: **nur** `magic-paths-bot`.
   Permissions: **Contents: Read and write**. Ablaufdatum nach Wunsch (danach neu einrichten).
   Sperren: denselben Schlüssel dort löschen.

## Zeitgeber (alle 15 Minuten)
GitHub startet geplante Läufe nur etwa alle 80–90 Minuten. Deshalb stößt **cron-job.org** (Konto von Olaf,
Job „Magic Paths Prüflauf“) den Lauf alle 15 Minuten an: `POST https://api.github.com/repos/frtgpo11/magic-paths-bot/actions/workflows/pruefen.yml/dispatches`,
Kopfzeilen `Authorization: Bearer <Schlüssel>`, `Accept: application/vnd.github+json`, `User-Agent: magic-paths-zeitgeber`,
Inhalt `{"ref":"main"}`, Antwort 204. Schlüssel „Magic Paths Zeitgeber“: nur dieses Repo, Recht **Actions: Read and write**,
läuft am 10.12.2027 ab (dann neu erzeugen und bei cron-job.org eintragen). Der GitHub-Zeitplan bleibt als Notlösung.

## Auf einem PC mitmachen
ZIP mit dem Ordner `hochladen` entpacken (an einen festen Ort, z. B. `Dokumente\MagicPaths-Hochladen`),
`Einrichten.cmd` doppelklicken, Spielordner bestätigen, Schlüssel einfügen. Fertig.
Herausnehmen: `Entfernen.cmd`. Probleme stehen in `hochladen.log` im selben Ordner.

## Grenzen
- GitHub startet die Läufe oft 5–15 Minuten zu spät; Meldungen kommen entsprechend später.
- Das Repo ist öffentlich: Charakternamen und Cooldown-Zeiten sind lesbar, Schlüssel und Token nicht.
- Hochladen beim Herunterfahren ist ein Versuch (Windows wartet nicht immer); sonst beim nächsten Start.
