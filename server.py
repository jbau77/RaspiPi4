#!/usr/bin/env python3
"""Baudrive – ein winziger persoenlicher Datei-Speicher.

Laeuft mit reinen Python-Bordmitteln (keine externen Pakete), ideal fuer
den Raspberry Pi 4. Dateien werden im Ordner ``data/`` abgelegt.

Konfiguration ueber Umgebungsvariablen:
  BAUDRIVE_PORT   Port (Standard: 8000)
  BAUDRIVE_HOST   Host/Interface (Standard: 0.0.0.0 = im ganzen Netz)
  BAUDRIVE_DATA   Ordner fuer die Dateien (Standard: ./data)
  BAUDRIVE_TOKEN  Optionales Passwort. Ist es gesetzt, muss jede Anfrage
                  den Header ``X-Auth-Token`` mit demselben Wert schicken.
"""

import json
import os
import re
import shutil
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("BAUDRIVE_DATA", BASE_DIR / "data")).resolve()
HOST = os.environ.get("BAUDRIVE_HOST", "0.0.0.0")
PORT = int(os.environ.get("BAUDRIVE_PORT", "8000"))
TOKEN = os.environ.get("BAUDRIVE_TOKEN", "")
INDEX_FILE = BASE_DIR / "index.html"

# Nur diese Zeichen sind in Dateinamen erlaubt – schuetzt vor Pfad-Tricks.
_SAFE_NAME = re.compile(r"^[^/\\\x00]+$")


def safe_path(name: str) -> Path:
    """Loest einen Dateinamen sicher innerhalb von DATA_DIR auf."""
    name = os.path.basename(name or "")
    if not name or name in (".", "..") or not _SAFE_NAME.match(name):
        raise ValueError("Ungueltiger Dateiname")
    target = (DATA_DIR / name).resolve()
    if target.parent != DATA_DIR:
        raise ValueError("Ungueltiger Pfad")
    return target


def human_size(num: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


class Handler(BaseHTTPRequestHandler):
    server_version = "Baudrive/1.0"

    # -- Hilfsfunktionen -------------------------------------------------
    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        if not TOKEN:
            return True
        return self.headers.get("X-Auth-Token", "") == TOKEN

    def _query(self):
        parsed = urllib.parse.urlparse(self.path)
        return parsed.path, urllib.parse.parse_qs(parsed.query)

    def _guard(self) -> bool:
        """True, wenn die Anfrage weiterlaufen darf."""
        if not self._authorized():
            self._send_json({"error": "Nicht autorisiert"}, 401)
            return False
        return True

    # -- GET -------------------------------------------------------------
    def do_GET(self):
        path, query = self._query()

        if path == "/" or path == "/index.html":
            return self._serve_index()
        if path == "/api/files":
            if not self._guard():
                return
            return self._list_files()
        if path in ("/api/download", "/api/raw"):
            if not self._guard():
                return
            return self._serve_file(query, inline=(path == "/api/raw"))

        self._send_json({"error": "Nicht gefunden"}, 404)

    def _serve_index(self):
        try:
            body = INDEX_FILE.read_bytes()
        except OSError:
            return self._send_json({"error": "index.html fehlt"}, 500)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _list_files(self):
        files = []
        total = 0
        for entry in sorted(DATA_DIR.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_file():
                continue
            stat = entry.stat()
            total += stat.st_size
            files.append({
                "name": entry.name,
                "size": stat.st_size,
                "size_human": human_size(stat.st_size),
                "modified": datetime.fromtimestamp(stat.st_mtime)
                .strftime("%d.%m.%Y %H:%M"),
            })
        usage = shutil.disk_usage(DATA_DIR)
        self._send_json({
            "files": files,
            "total": total,
            "total_human": human_size(total),
            "disk_free_human": human_size(usage.free),
        })

    def _serve_file(self, query, inline=False):
        name = (query.get("name") or [""])[0]
        try:
            target = safe_path(name)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, 400)
        if not target.is_file():
            return self._send_json({"error": "Datei nicht gefunden"}, 404)

        size = target.stat().st_size
        disposition = "inline" if inline else "attachment"
        quoted = urllib.parse.quote(target.name)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        self.send_header(
            "Content-Disposition",
            f"{disposition}; filename*=UTF-8''{quoted}",
        )
        self.end_headers()
        with target.open("rb") as fh:
            shutil.copyfileobj(fh, self.wfile)

    # -- PUT (Upload) ----------------------------------------------------
    def do_PUT(self):
        path, _ = self._query()
        if path != "/api/upload":
            return self._send_json({"error": "Nicht gefunden"}, 404)
        if not self._guard():
            return

        raw_name = self.headers.get("X-Filename", "")
        name = urllib.parse.unquote(raw_name)
        try:
            target = safe_path(name)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, 400)

        length = int(self.headers.get("Content-Length", "0"))
        tmp = target.with_suffix(target.suffix + ".part")
        remaining = length
        try:
            with tmp.open("wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
            tmp.replace(target)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            return self._send_json({"error": f"Fehler: {exc}"}, 500)
        self._send_json({"ok": True, "name": target.name})

    # -- DELETE ----------------------------------------------------------
    def do_DELETE(self):
        path, query = self._query()
        if path != "/api/files":
            return self._send_json({"error": "Nicht gefunden"}, 404)
        if not self._guard():
            return
        name = (query.get("name") or [""])[0]
        try:
            target = safe_path(name)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, 400)
        if not target.is_file():
            return self._send_json({"error": "Datei nicht gefunden"}, 404)
        target.unlink()
        self._send_json({"ok": True})

    # Ruhigeres Logging
    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Baudrive laeuft auf http://{HOST}:{PORT}")
    print(f"Datenordner: {DATA_DIR}")
    if TOKEN:
        print("Zugriffsschutz (X-Auth-Token) ist aktiv.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBaudrive wird beendet.")
        server.shutdown()


if __name__ == "__main__":
    main()
