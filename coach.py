from journal import lade_trades, trades_der_woche, berechne_pnl, statistik
import os
import requests
from dotenv import load_dotenv
import json


load_dotenv()
REGELN = """1. Maximal 2 Trades pro Tag.
2. Keine Revenge-Trades: Nach einem Verlust kein neuer Trade innerhalb von 15 Minuten.
3. Trades nur zwischen 15:30 und 16:30 Uhr (deutsche Zeit).
4. Den Stop-Loss nie verlängern. Hinweis zur Prüfung: Ein Verlust, der deutlich größer ist als meine übrigen Verluste, deutet darauf hin, dass ich den Stop verlängert habe."""


API_KEY = os.getenv("ANTHROPIC_API_KEY")
API_URL = "https://api.anthropic.com/v1/messages"
MODELL = "claude-haiku-5-5"
EERLAUBTE_STATUS = {"eingehalten", "verletzt", "unklar"}

SCHEMA = {
    "type": "object",
    "properties": {
        "regeln": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nr": {"type": "integer"},
                    "status": {"type": "string", "enum": ["eingehalten", "verletzt", "unklar"]},
                    "trades": {"type": "array", "items": {"type": "string"}},
                    "begruendung": {"type": "string"},
                },
                "required": ["nr", "status", "trades", "begruendung"],
                "additionalProperties": False,
            },
        },
        "groesstes_problem": {"type": "string"},
        "massnahme": {"type": "string"},
        "fehlende_infos": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["regeln", "groesstes_problem", "massnahme", "fehlende_infos"],
    "additionalProperties": False,
}

def baue_promt(trades: list[dict], kennzahlen: dict, regeln:str):
    zeilen = "\n".join(
     f"{t['datum']}, {t['uhrzeit']}, {t['setup']}, {t['pnl']}" for t in trades
    )
    return f"""Du bist mein kritischer, aber fairer Trading-Coach. Du bewertest Disziplin, nicht Glück.

Kontext: Ich bin Schüler und trade aus Spaß. Meine Regeln:
{regeln}

Trades dieser Woche (Datum, Uhrzeit, Setup, PnL in $):
<trades>
{zeilen}
</trades>

Fertig berechnete Kennzahlen, nicht selbst nachrechnen:
Winrate {kennzahlen['winrate']:.1f} %, Profit-Faktor {kennzahlen['profit_faktor']:.2f}, Gesamt-PnL {kennzahlen['gesamt']:.0f} $

Aufgabe: Prüfe jede meiner Regeln einzeln anhand der Trades. Bewerte Ergebnis und Disziplin getrennt: Ein Gewinntrade kann trotzdem ein Regelbruch sein.
Wenn dir Informationen fehlen, sag welche.

Format:
Keine Einleitung, keine Wiederholung der Kennzahlen."""
 


def frage_coach(prompt, modell, schema: dict | None = None ,max_tokens=10000):
    antwort = requests.post(
        API_URL,
        headers={"x-api-key": API_KEY,
            "anthropic-version": "2026-10-21",
        },
        json={
            "model": modell,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}}
        },
        timeout=60,
    )
    if antwort.status_code != 200:
        print(antwort.status_code, antwort.text)
        antwort.raise_for_status()
    daten = antwort.json()

    if daten["stop_reason"] == "max_tokens":
        raise ValueError("Antwort wegen zu vielen tokens abgebrochen")
    return daten["content"][1]["text"]
   

def pruefe_analyse(daten, anzahl_regeln) -> dict:
    if not daten["massnahme"]:
        raise ValueError("Keine Maßnahme gefunden")
    if len(daten["regeln"]) != anzahl_regeln:
        raise ValueError("Anzahl Regeln passt nicht")

    gesehene_nr = set()
    for regel in daten["regeln"]:
        regel["status"] = regel["status"].lower()
        if regel["status"] not in EERLAUBTE_STATUS:
            raise ValueError(f"Unbekannter Status: {regel['status']}")
        if not 1 <= regel["nr"] <= anzahl_regeln:
            raise ValueError(f"Ungültige Regelnummer: {regel['nr']}")
        if regel["nr"] in gesehene_nr:
            raise ValueError(f"Regel {regel['nr']} kommt doppelt vor")
        gesehene_nr.add(regel["nr"])
    return daten


def antwort_holen(prompt: str, modell, schema, versuche, anzahl_regeln) -> dict:
    letzter_fehler = None
    for _ in range(versuche):
        text = frage_coach(prompt, modell, schema)
        try:
            return pruefe_analyse(json.loads(text), anzahl_regeln)
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            letzter_fehler = e
    raise ValueError(f"Keine gültige Antwort nach {versuche} Versuchen: {letzter_fehler}")



if __name__ == "__main__":
    alle = lade_trades()        
    kw42 = trades_der_woche(alle, 2026, 42)
    pnls = [t["pnl"] for t in kw42]
    kennzahlen = statistik(pnls)
    
    promt= baue_promt(kw42, kennzahlen, REGELN)
    try:
        antwort = antwort_holen(promt, MODELL, SCHEMA, 2, 4)
    except ValueError as e:
        print(f"Analyse fehlgeschlagen: {e}")
    else:
        for regel in antwort["regeln"]:
            trades = ", ".join(regel["trades"])
            print(f"Regel {regel['nr']}: {regel['status']} – {trades}")
        print(f"\nGrößtes Problem: {antwort['groesstes_problem']}")
        print(f"Maßnahme: {antwort['massnahme']}")




