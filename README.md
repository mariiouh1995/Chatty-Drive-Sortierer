# Ablage

Lokaler Datei-Organizer für macOS, Google Drive für Desktop und iCloud Drive.

## Mac-App starten

`Ablage.app` liegt nach dem Build in `dist`. Sie enthält Python und die PDF-Laufzeit und benötigt zur Nutzung keine Entwicklungswerkzeuge. Für diesen Mac: App in `~/Applications` ablegen und per Doppelklick oder Spotlight öffnen. Im Menü „Ablage → Im Browser öffnen“ lässt sich dieselbe Sitzung im Browser nutzen. Die App muss dafür geöffnet bleiben.

1. Unter „Ablageregeln & Sammelordner“ einen **bestehenden** Drive-Ordner als Sammelordner auswählen. Die App erstellt niemals Ordner in Google Drive.
2. Bis zu 20 Dateien gleichzeitig hineinziehen oder auswählen. Größere Mengen laufen über eine Warteschlange. Die Mac-App überträgt bis zu 20 Dateien parallel mit ihrem nativen Upload-Client; Browser können die Zahl gleichzeitig aktiver Verbindungen begrenzen. Die Inhaltsanalyse läuft mit zwei parallelen Prüfungen. Bei einem Fehler werden die übrigen Uploads weiterverarbeitet. Alternativ iCloud Downloads laden und einzelne Dateien auswählen.
3. Inhaltsanalyse, Dublettenhinweis, vorgeschlagenen Namen und Ziel prüfen und bei Bedarf bearbeiten.
4. „Auswahl in Drive kopieren“ starten. Fortschritt und Ergebnisse stehen pro Datei in der Liste. Originale bleiben erhalten.

Die Mac-App startet einen Dienst ausschließlich auf `127.0.0.1` mit einem freien Port. Beim Beenden wird er beendet. Wenn im App-Fenster noch Dateien bearbeitet werden, ist das Beenden gesperrt. Browser-Sitzungen sollten vor dem Schließen der Mac-App ebenfalls abgeschlossen werden.

## Selbst bauen und GitHub

Voraussetzungen für den Build: Apple Silicon Mac, Xcode Command Line Tools und Python 3.10 oder neuer.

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

Die Schnellprüfung durchsucht Drive rekursiv, vergleicht zunächst Dateigrößen und anschließend SHA-256. So werden identische Dateien auch unter anderen Namen und in anderen Ordnern gefunden. Hashes werden innerhalb eines Prüfprozesses für unveränderte Dateien wiederverwendet. Ausgeschlossen sind versteckte Dateien und symbolische Links.

Die Vorprüfung ist auf etwa 1,5 Sekunden, 5.000 Verzeichniseinträge und Quelldateien bis 64 MB begrenzt. Ist die Prüfung unvollständig, wird dies ausdrücklich angezeigt; „keine Dublette“ wird dann nicht behauptet. Ein äußerer Prüfprozess beendet langsame Cloud-Zugriffe nach etwa 2,5 Sekunden. Beim Ablegen wird erneut nach Dubletten gesucht. Große Dateien erhalten weiterhin den Hinweis zur unvollständigen Dublettenprüfung. Dateien mit gleichem Zielnamen und anderem Inhalt werden unabhängig davon niemals überschrieben. Jede neue Kopie wird vollständig per SHA-256 geprüft; die Kopierdauer hängt von der Dateigröße ab.

## Verbindung und Grenzen

Die App nutzt die bestehenden macOS-Synchronisationsordner. Google Drive wird aus den lokal eingebundenen Konten erkannt (bei mehreren Konten das erste in alphabetischer Reihenfolge). Alternative Pfade lassen sich über `ABLAGE_DRIVE_PATH` und `ABLAGE_DOWNLOADS_PATH` setzen. Drive für Desktop und iCloud müssen angemeldet bleiben. Die Anzeige prüft die lokale Erreichbarkeit alle 30 Sekunden, nicht den Cloud-Uploadstatus. „Kopiert & geprüft“ bestätigt die lokale Kopie. Die App ist nur auf diesem Computer erreichbar. Der Mac und der Dienst müssen laufen.

Einzelne Uploads sind auf 20 GB begrenzt. Zwischengespeicherte Uploads, Regeln und Verlauf liegen unter `~/Library/Application Support/Ablage`, getrennt von Quellcode und App-Updates. Mit `ABLAGE_DATA_DIR` lässt sich ein anderer lokaler Datenordner wählen. Nicht abgelegte Uploads können dort manuell bereinigt werden.

## Prüfung

`python3 test_server.py` prüft Inhaltsdatum, Dateinamenvorschlag, inhaltsbasierte Regeln, Dubletten unter anderen Namen, Kopien, Originalerhalt, Überschreibschutz und die Sperre neuer Ordner mit temporären Testdaten.

## Speicherorte und Sitemap

Unter „Speicherorte & Laufwerke“ wird eine kompakte Übersicht erkannt: Google Drive und weitere lokal eingebundene Clouds, iCloud, lokale Benutzerordner, das Startlaufwerk sowie angeschlossene bzw. eingebundene Laufwerke unter `/Volumes`. „Lokalen Ordner auswählen“ verwendet in der Mac-App die native Ordnerauswahl. Im Browser kann ein absoluter Pfad hinzugefügt werden.

Die Ordnerstruktur wird erst beim Aufklappen eines Speicherorts gelesen. Pro Ausschnitt gelten zwei Ordnerebenen, bis zu 20 Unterordner je Ebene und insgesamt maximal 200 Einträge sowie ein Zeitbudget. Unvollständige Ausschnitte, getrennte Laufwerke und fehlende Berechtigungen werden angezeigt. Versteckte Einträge und symbolische Links werden übersprungen; Dateiinhalte werden für die Sitemap nicht gelesen. Langsame Laufwerke werden nach spätestens etwa 2,5 Sekunden als unvollständig markiert; die Prüfung läuft in einem getrennten Prozess. Die Kapazitätsanzeige bezieht sich auf das Dateisystem, nicht auf ein Cloud-Kontingent. Zusätzliche Speicherorte bleiben ausschließlich lokal gespeichert. Keine Ordner werden erstellt.

## Sicherheit

Siehe [SECURITY.md](SECURITY.md). Der Dienst ist ausschließlich auf Loopback erreichbar. API-Aufrufe benötigen einen zufälligen, bei jedem Start erneuerten Sitzungsschlüssel. Host- und Herkunftsprüfungen, Schutz vor Framing sowie eine restriktive Content Security Policy verhindern typische Angriffe aus fremden Webseiten. Die native Übertragung akzeptiert nur durch Auswahl oder Drag-and-drop registrierte Dateien, sendet ausschließlich an den eigenen Loopback-Dienst und verwendet keine Cookies, gespeicherten Zugangsdaten oder Weiterleitungen.

Die App meldet sich nicht bei Google oder Apple an und speichert keine Konto-Passwörter oder OAuth-Tokens. Die bereits installierten Synchronisationsprogramme verwalten diese Verbindungen. Das schützt nicht vor bereits eingeschleuster Schadsoftware mit denselben Benutzerrechten. Die App ist noch nicht Apple-notarisiert oder unabhängig sicherheitsgeprüft.

Bereits hochgeladene, noch nicht abgelegte Dateien werden nach einem App-Neustart aus dem privaten Zwischenspeicher wiederhergestellt. Sie werden zunächst nicht ausgewählt und können erneut geprüft werden.

## Zielvorschläge und Bestätigung

Der gewünschte Sammelordner ist `00_Eingang/Manuell zuordnen`. Er muss bereits in der lokalen Drive-Ansicht vorhanden sein; er wird niemals neu erstellt. Der Ordnerindex umfasst auch Unterordner, arbeitet mit einem Zeitlimit und markiert unvollständige Ergebnisse. Die bestehende Drive-Synchronisation muss die aktuelle Cloud-Struktur bereitstellen. Ein in Google Drive online vorhandener, lokal aber nicht verfügbarer Ordner kann noch nicht als Kopierziel verwendet werden.

Die lokale Zuordnung nutzt eindeutige Stichwortregeln und eindeutige Bezüge zwischen Dateiname/lesbarem Inhalt und vorhandenen Ordnernamen. Bei mehreren passenden Zweigen oder fehlendem Bezug wird der Sammelordner vorgeschlagen. Das ist eine nachvollziehbare Heuristik und keine allgemeine semantische KI-Klassifikation. Alle Vorschläge sind änderbar.

Vor jeder Ablage muss „Ziel bestätigen“ für die Datei betätigt werden. Die Bestätigung ist an die Datei, ihre Größe/Änderungszeit, den Namen und das konkrete Ziel gebunden. Änderungen heben die Bestätigung auf; auch der Server weist unbestätigte bzw. veränderte Aufträge ab.

## Version 0.4 – Prüfung und gemeinsame Freigabe

Die Verbindungsanzeige trennt die Lesbarkeit der lokalen Drive-Ansicht, die Vollständigkeit des lokalen Ordnerindex und die Cloud-Bestätigung. Ohne direkten Cloud-Nachweis bleibt diese ausdrücklich „nicht geprüft“. Ein lokal lesbarer Ordner allein wird nicht als erfolgreiche Cloud-Verbindung oder bestätigter Upload ausgegeben.

Die Dokumenterkennung gewichtet Überschriften, typische beschriftete Belegmerkmale und Dateinamen. Bloße Erwähnungen von „Rechnung“ in einem Angebot führen nicht zur Rechnungsklassifikation. Hinweise, Konfidenz und Datumsquelle stehen in der Vorschau. DD-MM-YYYY wird zusätzlich erkannt. Ein eindeutig beschriftetes Inhaltsdatum wird bei einem Konflikt als Vorschlag gezeigt; die Warnung bleibt erhalten und der Originalname wird standardmäßig bewahrt. Unter den gemeinsamen Regeln ist die bisherige Vereinheitlichung weiter wählbar.

„Auswahl prüfen & freigeben“ zeigt den gesamten ausgewählten Stapel mit Originalnamen, Namensvorschlägen, Zielordnern und Hinweisen. Erst ein ausdrückliches Bestätigen nach der Kontroll-Checkbox erzeugt Freigaben. Der separate Ablageknopf führt die Kopien aus. Änderungen an Datei, Namen, Ziel oder gemeinsamen Regeln machen alte Freigaben serverseitig ungültig. Eine Freigabe selbst schreibt noch keine Cloud-Dateien.

Die App veröffentlicht ihre versionierten Regeln nach `~/Library/Application Support/Ablage/shared-policy.json`. `ablage-server --prepare-downloads` erstellt nur lokale Prüfmetadaten und niemals Uploads. Vorbereitete Downloads werden über die entsprechende Schaltfläche in die App geholt und müssen denselben Freigabeweg durchlaufen. Originale bleiben erhalten. Bereits von der App verarbeitete Quellen werden anhand ihrer Quelle, Größe und Änderungszeit nicht erneut angeboten; geänderte Quellen gelten als neue Prüfung.

Historische Downloads-Migrationsnachweise werden bei passenden Quellpfaden übernommen, aber nicht mit aktuellen Cloud-Nachweisen verwechselt. Solche Vorbereitungsfälle bleiben zur Cloud-Prüfung gesperrt. Die täglichen Vorbereitungsläufe verwenden dasselbe Regelwerk. Die App übernimmt keine Zugangsdaten oder Freigaberechte aus der früheren Migration.
