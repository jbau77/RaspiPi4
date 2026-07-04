# Baudrive

Dein persönlicher Datei-Speicher („eigene Cloud") für den **Raspberry Pi 4** –
selbst geschrieben, mit einer Weboberfläche in HTML und einem winzigen
Backend, das **nur mit Python-Bordmitteln** läuft (keine Installation von
zusätzlichen Paketen nötig).

## Funktionen

- 📤 Dateien per **Drag & Drop** oder Klick hochladen (mit Fortschrittsanzeige)
- 📁 Dateiliste mit Größe und Änderungsdatum
- ⬇ Herunterladen und 🗑 Löschen
- 🔎 Suche in den Dateinamen
- 💾 Anzeige von belegtem und freiem Speicher
- 🔒 Optionaler Zugriffsschutz per Passwort/Token
- 🛡️ Schutz vor Pfad-Tricks (Zugriff nur innerhalb des Datenordners)

## Schnellstart (zum Testen)

```bash
python3 server.py
```

Dann im Browser öffnen: <http://localhost:8000>
(oder vom Pi aus im Netzwerk: `http://<IP-des-Pi>:8000`).

Hochgeladene Dateien landen im Ordner `data/`.

## Konfiguration

Der Server wird über Umgebungsvariablen eingestellt:

| Variable         | Standard   | Bedeutung                                              |
|------------------|------------|--------------------------------------------------------|
| `BAUDRIVE_PORT`  | `8000`     | Port                                                   |
| `BAUDRIVE_HOST`  | `0.0.0.0`  | Netzwerk-Interface (`0.0.0.0` = im ganzen Netz)        |
| `BAUDRIVE_DATA`  | `./data`   | Ordner für die Dateien                                 |
| `BAUDRIVE_TOKEN` | *(leer)*   | Ist er gesetzt, muss ein Passwort/Token eingegeben werden |

Beispiel mit Zugriffsschutz auf einer externen USB-Platte:

```bash
BAUDRIVE_TOKEN=mein-geheimes-passwort \
BAUDRIVE_DATA=/media/pi/usbstick/baudrive \
python3 server.py
```

## Als Dienst auf dem Raspberry Pi einrichten (systemd)

Damit Baudrive automatisch beim Hochfahren startet:

```bash
# Projekt z. B. nach /home/pi/RaspiPi4 kopieren, dann:
sudo cp baudrive.service /etc/systemd/system/baudrive.service
# In der Datei ggf. User/Pfad/Port/Token anpassen:
sudo nano /etc/systemd/system/baudrive.service

sudo systemctl daemon-reload
sudo systemctl enable --now baudrive
sudo systemctl status baudrive      # Status prüfen
journalctl -u baudrive -f           # Live-Log
```

## Von Infomaniak auf den Pi umziehen

1. Bestehende Baudrive-Dateien von Infomaniak herunterladen (per FTP/SFTP).
2. Die Nutzdaten in den Ordner `data/` (bzw. `BAUDRIVE_DATA`) legen.
3. Baudrive wie oben als Dienst starten.
4. Für Zugriff von außerhalb des Heimnetzes: einen Reverse-Proxy mit HTTPS
   davorschalten (z. B. Caddy oder nginx) und/oder DynDNS + Portfreigabe
   einrichten. `BAUDRIVE_TOKEN` sollte dann unbedingt gesetzt sein.

## Sicherheitshinweise

- Der eingebaute Server ist bewusst schlank. Für den Zugriff aus dem
  **öffentlichen Internet** immer einen **Reverse-Proxy mit HTTPS**
  (z. B. Caddy) davorschalten und `BAUDRIVE_TOKEN` setzen.
- Dateinamen werden gegen Pfad-Tricks (`../`) abgesichert.

## Projektstruktur

```
RaspiPi4/
├── server.py          # Backend (Python-Standardbibliothek)
├── index.html         # Weboberfläche (HTML/CSS/JS)
├── baudrive.service   # systemd-Dienst für Autostart
├── data/              # Hochgeladene Dateien (nicht im Repo)
└── README.md
```
