<p align="center"><img src="logo.png" width="128" alt="Redefluss"></p>

# Redefluss

Diktieren unter Windows mit Whisper. Du drückst ein Tastenkürzel, sprichst, und der Text steht in dem Fenster, in dem du gerade schreibst: Chat, Browser, Word, E-Mail.

Die Spracherkennung läuft auf dem eigenen Rechner. Es gibt kein Konto, kein Limit und keine Kosten, und nichts Gesprochenes verlässt den PC.

## Was es kann

- Runder Knopf, der immer im Vordergrund bleibt, plus Symbol unten rechts in der Taskleiste
- Tastenkürzel **Strg + Alt + D**: einmal drücken zum Starten, noch einmal zum Beenden. Oder gedrückt halten und loslassen.
- Text landet an der Cursorstelle im aktiven Fenster
- Deutsch mit Satzzeichen und Groß- und Kleinschreibung, andere Sprachen sind einstellbar
- „Äh“, „ähm“ und „hm“ werden gestrichen
- Festes Zielfenster wählbar, zum Beispiel ein Chat: Der Text geht dorthin, egal wo du gerade bist, und wird auf Wunsch gleich abgeschickt
- Knopf lässt sich verschieben und minimieren, das Kürzel geht auch ohne Knopf
- Startet auf Wunsch mit Windows

## Voraussetzungen

- Windows 10 oder 11
- Etwa 4 GB freier Platz mit NVIDIA-Grafikkarte, etwa 1 GB ohne
- Internet für die Einrichtung (Pakete und Modell werden einmal heruntergeladen)
- Python 3.10 bis 3.14. Fehlt es, bietet die Einrichtung an, es zu installieren.

Mit einer NVIDIA-Grafikkarte ab 3 GB Speicher läuft das große Modell `large-v3-turbo`. Ohne läuft das kleinere Modell `small` auf der CPU. Das ist langsamer und macht mehr Fehler, reicht aber für normale Texte.

| Rechner | Modell | 15 Sekunden Sprache brauchen |
|---|---|---|
| RTX 4060 | large-v3-turbo | 0,4 Sekunden |
| i5-12400F ohne Grafikkarte | small | etwa 2 Sekunden |

## Installation

1. [ZIP herunterladen](https://github.com/Vanbummel/redefluss/archive/refs/heads/main.zip) und in einen Ordner entpacken, der bleiben darf, zum Beispiel `C:\Redefluss`.
2. Doppelklick auf `Einrichten.bat`. Windows fragt bei heruntergeladenen Dateien nach: „Weitere Informationen“ und „Trotzdem ausführen“.
3. Warten. Die Einrichtung lädt je nach Rechner 0,5 bis 3 GB und startet Redefluss am Ende.

Danach startest du über `Redefluss.lnk` im Ordner oder im Startmenü unter „Redefluss“.

## Diktieren

1. In das Feld klicken, in dem der Text landen soll.
2. **Strg + Alt + D** drücken oder den Knopf anklicken. Der Knopf wird rot und zeigt den Pegel.
3. Sprechen.
4. Noch einmal drücken oder klicken. Der Text erscheint an der Cursorstelle.

Der Knopf nimmt dem Fenster den Fokus nicht weg, der Cursor bleibt also, wo er ist. Wer lieber hält: Kürzel gedrückt halten, sprechen, loslassen. Ab einer halben Sekunde zählt es als Halten.

Satzzeichen setzt Whisper selbst, „Punkt“ und „Komma“ muss man nicht ansagen. Rechtsklick auf den roten Knopf verwirft die Aufnahme.

## Festes Ziel und Absenden

Normalerweise landet der Text im aktiven Fenster. Im Menü unter „Ziel“ stehen alle offenen Fenster. Wählst du eins aus, geht jedes Diktat dorthin: Redefluss holt das Fenster kurz nach vorn, fügt ein und springt zurück in das Fenster, in dem du warst. „Aktives Fenster“ stellt das alte Verhalten wieder her.

Mit dem Haken „Nach dem Einfügen absenden“ drückt Redefluss danach Enter. In einem Chat ist die Nachricht damit abgeschickt.

- Redefluss kennt Fenster, keine Eingabefelder. Der Text landet dort, wo im Zielfenster der Cursor steht. Bei Chat-Programmen ist das fast immer das Eingabefeld.
- Im Browser zählt der Tab, der im Zielfenster gerade offen ist. Für ein festes Ziel den Chat als eigene App oder in einem eigenen Browserfenster öffnen.
- Mit Absenden geht der Text raus, ohne dass du ihn vorher liest.
- In der halben Sekunde, in der das Zielfenster vorn ist, landen auch eigene Tastendrücke dort. Kurz warten, bis der Fokus zurück ist.
- Ist das Ziel nicht offen, zeigt der Knopf kurz den Fehler und der Text liegt in der Zwischenablage.

## Knopf und Symbol

- Ziehen verschiebt den Knopf, die Stelle wird gemerkt.
- Fährt die Maus darüber, erscheint oben rechts ein Minus. Ein Klick darauf minimiert den Knopf.
- Rechtsklick öffnet das Menü: Diktat starten, Minimieren, Ziel, Nach dem Einfügen absenden, Letzten Text kopieren, Mit Windows starten, Einstellungen, Neu starten, Beenden.
- Mikrofon heißt bereit, rot Aufnahme, gelbe Punkte rechnet, rotes Mikrofon Fehler.

Das Symbol in der Taskleiste zeigt dieselben Farben. Linksklick blendet den Knopf ein oder aus, Rechtsklick öffnet das Menü. Zum Spielen oder für Vollbild-Programme den Knopf minimieren und nur das Kürzel benutzen.

Windows versteckt neue Symbole oft. Einschalten unter Einstellungen → Personalisierung → Taskleiste → Weitere Taskleistensymbole → „Python“.

## Einstellungen

Stehen in `config.json` im Ordner (Menü → Einstellungen). Nach dem Speichern: Menü → Neu starten.

| Eintrag | Bedeutung |
|---|---|
| `tastenkuerzel` | z. B. `ctrl+alt+d`, `f9`, `ctrl+shift+d`, `pause` |
| `modell` | `auto` wählt nach Rechner. Fest einstellbar: `large-v3-turbo`, `large-v3`, `medium`, `small`, `base`. Ein neues Modell wird beim nächsten Start einmal heruntergeladen. |
| `sprache` | `de`, `en` … oder `null` für automatische Erkennung |
| `geraet` | `auto`, `cuda` (Grafikkarte) oder `cpu` |
| `eigene_woerter` | Namen und Fachbegriffe, die richtig geschrieben werden sollen, z. B. `["Kubernetes", "Meyer GmbH"]` |
| `fuellwoerter_entfernen` | `true` streicht äh, ähm, hm |
| `zwischenablage_wiederherstellen` | `true` stellt nach dem Einfügen wieder her, was vorher kopiert war |
| `modell_entladen_nach_minuten` | `0` lässt das Modell geladen. Mit z. B. `10` wird es nach zehn Minuten Pause entladen, das nächste Diktat dauert dann ein paar Sekunden länger. |
| `mikrofon` | `null` nimmt das Standardmikrofon von Windows, sonst Gerätename oder Nummer |
| `knopf_groesse` | Durchmesser in Pixeln, Standard 44 |
| `ziel`, `absenden` | Werden über das Menü gesetzt, siehe „Festes Ziel und Absenden“ |

## Wenn etwas nicht geht

- **Kürzel reagiert nicht:** Ein anderes Programm benutzt es schon. Redefluss meldet das beim Start. Anderes Kürzel in `config.json` eintragen.
- **Text kommt nicht an:** In Fenster, die als Administrator laufen, kann Redefluss nichts einfügen. Menü → Letzten Text kopieren und von Hand einfügen.
- **Falsches Mikrofon:** In Windows das Standardgerät für Aufnahme umstellen oder `mikrofon` in `config.json` setzen.
- **Roter Punkt oder rotes Mikrofon:** Die Ursache steht in `redefluss.log` im Ordner.

## Datenschutz

Aufnahme und Erkennung laufen lokal. Ins Internet geht Redefluss nur bei der Einrichtung und wenn ein neues Modell geladen wird (PyPI und Hugging Face). Aufnahmen werden nicht gespeichert, im Log stehen nur Dauer und Zeichenzahl.

## Entfernen

Menü → „Mit Windows starten“ ausschalten, Redefluss beenden, Ordner löschen. Die Verknüpfung im Startmenü liegt unter `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Redefluss.lnk`.

## Technik

Eine Python-Datei (`redefluss.pyw`) mit [faster-whisper](https://github.com/SYSTRAN/faster-whisper) für die Erkennung, `sounddevice` für die Aufnahme und Tkinter für den Knopf. Hotkey, Taskleistensymbol und Einfügen laufen direkt über die Windows-API. Die Whisper-Modelle stammen von OpenAI.

Test ohne Mikrofon mit einer WAV-Datei:

```
.venv\Scripts\python.exe redefluss.pyw --datei aufnahme.wav
```

## Lizenz

MIT, siehe [LICENSE](LICENSE).
