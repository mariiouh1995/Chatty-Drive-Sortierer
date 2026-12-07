# Ablage

Lokaler Datei-Organizer für macOS, Google Drive für Desktop und iCloud Drive.

## Mac-App starten

`Ablage.app` liegt nach dem Build in `dist`. Sie enthält Python und die PDF-Laufzeit und benötigt zur Nutzung keine Entwicklungswerkzeuge. Für diesen Mac: App in `~/Applications` ablegen und per Doppelklick oder Spotlight öffnen. Im Menü „Ablage → Im Browser öffnen“ lässt sich dieselbe Sitzung im Browser nutzen. Die App muss dafür geöffnet bleiben.

1. Unter „Ablageregeln & Sammelordner“ einen **bestehenden** Drive-Ordner als Sammelordner auswählen. Die App erstellt niemals Ordner in Google Drive.
2. Dateien hineinziehen oder iCloud Downloads laden und einzelne Dateien auswählen.
3. Inhaltsanalyse, Dublettenhinweis, vorgeschlagenen Namen und Ziel prüfen und bei Bedarf bearbeiten.
4. „Auswahl in Drive kopieren“ starten. Fortschritt und Ergebnisse stehen pro Datei in der Liste. Originale bleiben erhalten.

Die Mac-App startet einen Dienst ausschließlich auf `127.0.0.1` mit einem freien Port. Beim Beenden wird er beendet. Wenn im App-Fenster noch Dateien bearbeitet werden, ist das Beenden gesperrt. Browser-Sitzungen sollten vor dem Schließen der Mac-App ebenfalls abgeschlossen werden.

## Selbst bauen und GitHub

Voraussetzungen für den Build: Apple Silicon Mac, Xcode Command Line Tools und Python 3.9 oder neuer.

```sh
python3 -m venv .build-venv
.build-venv/bin/python -m pip install -r requirements-build.txt
scripts/build-mac.sh
```

Ausgabe: `dist/Ablage.app` und `dist/Ablage-Apple-Silicon.zip`. Der GitHub-Workflow baut und testet die App bei Änderungen an `main`, bei Pull Requests und auf manuellen Aufruf. Der ZIP-Download steht als Workflow-Artefakt bereit. Der Build ist lokal ad hoc signiert; es gibt noch keine Apple-Developer-Signatur oder Notarisierung für eine öffentliche Verteilung. Für die Entwicklung kann der Dienst mit `.build-venv/bin/python server.py` gestartet werden.

## Inhaltsprüfung und Namen

Unterstützt: Text, Markdown, CSV, JSON, XML, HTML, Log, Kalendertext, E-Mail-Text, DOCX und PDF mit Textschicht. Die Textprüfung läuft in einem separaten Prozess mit drei Sekunden Zeitlimit; sie liest höchstens 160 KB Text, bei Word maximal 2 MB XML und bei PDF die ersten vier Seiten. Die PDF-Laufzeit ist in der Mac-App enthalten.

Vorschläge folgen `YYYY-MM-DD – Thema.ext`. Ein vorhandenes Datum wird übernommen; fehlt es, werden beschriftete Inhaltsdaten bevorzugt, danach ein einzelnes eindeutig erkanntes Datum im Text. Unterstützte Datumsformate: YYYY-MM-DD (auch Unterstrich/Punkt) und DD.MM.YYYY bzw. DD/MM/YYYY. Mehrere unklare Daten, fehlende Daten und Widersprüche sind sichtbar. Das Dateisystemdatum wird nie als Inhaltsdatum ausgegeben. Die Themensuche nutzt lesbare Titel und Dokumentbegriffe. Die Vorschläge sind lokale Heuristiken, keine semantische KI-Analyse; Originale werden nicht umbenannt.

Für Bilder, Videos und Scan-PDFs gibt es noch keine OCR oder audiovisuelle Inhaltsanalyse. Diese Fälle erfordern manuelle Prüfung. Stichwortregeln suchen sowohl im Dateinamen als auch im extrahierten Inhalt. Bei mehreren passenden Zielordnern wird der bestehende Sammelordner vorgeschlagen.

## Dubletten und Geschwindigkeit

Die Schnellprüfung durchsucht Drive rekursiv, vergleicht zunächst Dateigrößen und anschließend SHA-256. So werden identische Dateien auch unter anderen Namen und in anderen Ordnern gefunden. Hashes werden für unveränderte Dateien im Arbeitsspeicher wiederverwendet. Ausgeschlossen sind versteckte Dateien und symbolische Links.

Die Vorprüfung ist auf etwa 1,5 Sekunden, 5.000 Verzeichniseinträge und Quelldateien bis 64 MB begrenzt. Ist die Prüfung unvollständig, wird dies ausdrücklich angezeigt; „keine Dublette“ wird dann nicht behauptet. Cloud-Platzhalter und langsame Dateisystemzugriffe können diese Zeit verlängern. Beim Ablegen wird erneut nach Dubletten gesucht. Große Dateien erhalten weiterhin den Hinweis zur unvollständigen Dublettenprüfung. Dateien mit gleichem Zielnamen und anderem Inhalt werden unabhängig davon niemals überschrieben. Jede neue Kopie wird vollständig per SHA-256 geprüft; die Kopierdauer hängt von der Dateigröße ab.

## Verbindung und Grenzen

Die App nutzt die bestehenden macOS-Synchronisationsordner. Google Drive wird aus den lokal eingebundenen Konten erkannt (bei mehreren Konten das erste in alphabetischer Reihenfolge). Alternative Pfade lassen sich über `ABLAGE_DRIVE_PATH` und `ABLAGE_DOWNLOADS_PATH` setzen. Drive für Desktop und iCloud müssen angemeldet bleiben. Die Anzeige prüft die lokale Erreichbarkeit alle 30 Sekunden, nicht den Cloud-Uploadstatus. „Kopiert & geprüft“ bestätigt die lokale Kopie. Die App ist nur auf diesem Computer erreichbar. Der Mac und der Dienst müssen laufen.

Einzelne Uploads sind auf 20 GB begrenzt. Zwischengespeicherte Uploads, Regeln und Verlauf liegen unter `~/Library/Application Support/Ablage`, getrennt von Quellcode und App-Updates. Mit `ABLAGE_DATA_DIR` lässt sich ein anderer lokaler Datenordner wählen. Nicht abgelegte Uploads können dort manuell bereinigt werden.

## Prüfung

`python3 test_server.py` prüft Inhaltsdatum, Dateinamenvorschlag, inhaltsbasierte Regeln, Dubletten unter anderen Namen, Kopien, Originalerhalt, Überschreibschutz und die Sperre neuer Ordner mit temporären Testdaten.
