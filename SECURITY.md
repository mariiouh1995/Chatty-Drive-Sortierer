# Sicherheitsmodell

Ablage ist eine lokale Mac-App mit einem HTTP-Dienst ausschließlich auf `127.0.0.1`. Es gibt keinen Internet-Server, keine Fernsteuerung, keine Kontenanmeldung und keine Weitergabe von Dateiinhalten an KI-Dienste. Google Drive und iCloud synchronisieren über die auf dem Mac eingerichteten Programme.

## Eingebaute Schutzmaßnahmen

- API-Lese- und Schreibzugriffe erfordern einen kryptografisch zufälligen Sitzungsschlüssel (256 Bit Entropie), der bei jedem Start erneuert wird. Er steht nicht in der URL oder in HTTP-Logs.
- Exakte Host-Prüfung gegen die eigene Loopback-Adresse und den aktuellen Port begrenzt DNS-Rebinding. Fremde Origins und Cross-Site-API-Aufrufe werden verworfen. Es gibt keine CORS-Freigabe.
- Content Security Policy erlaubt nur eigene Skripte und ein pro Sitzung erzeugtes Nonce für den eingebetteten App-Code. Externe Verbindungen, Formulare, Plugins und Einbettung in fremde Frames werden unterbunden. Benutzertexte werden mit `textContent` bzw. als Eingabewerte angezeigt.
- Die native Dateibrücke akzeptiert Nachrichten nur aus dem eigenen Hauptfenster mit passender Loopback-Adresse und passendem Port. Uploads verwenden temporäre Dateireferenzen aus Ordner-/Dateiauswahl oder Drag-and-drop. JavaScript kann keine beliebigen Pfade zum Hochladen übergeben.
- Der native Upload-Client nutzt eine flüchtige URLSession ohne Cookies, Credential Storage oder Proxy und folgt keinen Weiterleitungen. Er sendet nur an die feste lokale Dienstadresse.
- App-Daten werden mit privaten Benutzerrechten gespeichert (Verzeichnis 0700, neue Dateien durch umask 0077). Antworten werden nicht gecacht. Sitzungsschlüssel und Dateiinhalte werden nicht protokolliert.
- Dateinamen mit Pfadtraversal, versteckten Namen oder Steuerzeichen werden abgewiesen. Symbolische Links werden beim Ablegen und beim Durchsehen von Laufwerken nicht verfolgt. Zielordner müssen bereits bestehen; fremde Inhalte werden nicht überschrieben.
- Maximal 20 Uploads gleichzeitig, Übertragung in kleinen Blöcken, Größenlimit von 20 GB je Datei, Speicherreservierung und Socket-Timeout begrenzen Ressourcenverbrauch. Inhaltsanalyse und Zugriffe für Dubletten-/Laufwerksprüfungen laufen separat mit festen Zeitlimits.
- Die Sitemap liest nur eine begrenzte Ordnerstruktur. Weitere Speicherorte müssen zuerst explizit hinzugefügt werden; die Übersicht ändert dort keine Dateien.
- GitHub Actions haben standardmäßig nur Leserechte. Verwendete Actions sind auf Commit-SHAs festgelegt. Bekannte Sicherheitslücken in den festgelegten Build-/PDF-Abhängigkeiten werden vor jedem GitHub-Build mit pip-audit geprüft. Ein erfolgreicher Audit ist eine Momentaufnahme, keine Sicherheitsgarantie.

## Grenzen

Die App ist kein Schutz gegen Schadsoftware, Administratoren oder andere Prozesse mit denselben Benutzerrechten: Diese könnten lokale Dateien oder den lokalen Sitzungsschlüssel lesen. Die App läuft ohne App-Sandbox, damit sie die ausdrücklich gewählten lokalen Ordner und Laufwerke nutzen kann. macOS-Zugriffsrechte bleiben wirksam. Die lokale Ad-hoc-Signatur ist keine Apple-Notarisierung und kein unabhängiges Sicherheitsaudit.

Die App bestätigt die lokale, per SHA-256 geprüfte Kopie. Sie kann weder den anschließenden Cloud-Upload noch die Sicherheit des Google-/Apple-Kontos bestätigen. Zugangsdaten, Kontoeinstellungen und Sicherheitsfunktionen dieser Anbieter werden von Ablage nicht verwaltet.
