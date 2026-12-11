"""Telegram-Anbindung (PROJ-19): senden, bearbeiten, Klicks abholen. Nur Standardbibliothek."""
import json
import urllib.error
import urllib.request


class TelegramFehler(Exception):
    pass


class Telegram:
    def __init__(self, token, chat):
        self.basis = f"https://api.telegram.org/bot{token}/"
        self.chat = str(chat)

    def _rufen(self, methode, daten):
        anfrage = urllib.request.Request(self.basis + methode, data=json.dumps(daten).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                ergebnis = json.loads(antwort.read().decode("utf-8"))
        except urllib.error.HTTPError as fehler:
            try:
                text = json.loads(fehler.read().decode("utf-8")).get("description", "")
            except Exception:
                text = ""
            raise TelegramFehler(f"{methode}: HTTP {fehler.code} {text}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as fehler:
            raise TelegramFehler(f"{methode}: {fehler}") from None
        if not ergebnis.get("ok"):
            raise TelegramFehler(f"{methode}: {ergebnis.get('description')}")
        return ergebnis["result"]

    @staticmethod
    def _tastatur(knoepfe):
        return {"inline_keyboard": [[k] for k in knoepfe]}

    def senden(self, text, knoepfe):
        daten = {"chat_id": self.chat, "text": text, "parse_mode": "HTML"}
        if knoepfe:
            daten["reply_markup"] = self._tastatur(knoepfe)
        return self._rufen("sendMessage", daten)["message_id"]

    def bearbeiten(self, nachricht_id, text, knoepfe):
        self._rufen("editMessageText", {"chat_id": self.chat, "message_id": int(nachricht_id), "text": text,
                                        "parse_mode": "HTML", "reply_markup": self._tastatur(knoepfe)})

    def klicks(self, offset):
        """Neue Knopf-Klicks seit offset. Gibt (liste, neuer_offset) zurück."""
        updates = self._rufen("getUpdates", {"offset": offset, "timeout": 0,
                                             "allowed_updates": ["callback_query"]})
        neu = offset
        liste = []
        print(f"Telegram: {len(updates)} neue Ereignisse")
        for u in updates:
            neu = max(neu, u["update_id"] + 1)
            q = u.get("callback_query")
            if not q:
                print(f"  übersprungen (kein Klick): {[k for k in u if k != 'update_id']}")
                continue
            chat = str((q.get("message") or {}).get("chat", {}).get("id"))
            if chat != self.chat:
                print(f"  übersprungen (andere Gruppe): {chat}")
                continue
            von = q.get("from") or {}
            name = " ".join(x for x in (von.get("first_name"), von.get("last_name")) if x) or von.get("username") or "?"
            liste.append({"id": q["id"], "daten": q.get("data"), "von": name,
                          "nachricht": (q.get("message") or {}).get("message_id")})
        return liste, neu

    def diagnose(self):
        """Webhook und wartende Ereignisse (zur Fehlersuche, ohne Token auszugeben)."""
        try:
            info = self._rufen("getWebhookInfo", {})
            print(f"Telegram: Webhook {'gesetzt' if info.get('url') else 'keiner'}, "
                  f"wartend {info.get('pending_update_count')}, letzter Fehler: {info.get('last_error_message')}")
        except TelegramFehler as fehler:
            print(f"Telegram-Diagnose: {fehler}")

    def klick_beantworten(self, klick_id, text):
        try:
            self._rufen("answerCallbackQuery", {"callback_query_id": klick_id, "text": text})
        except TelegramFehler:
            pass  # Klicks sind nach einiger Zeit zu alt zum Beantworten; die Nachricht wird trotzdem abgehakt
