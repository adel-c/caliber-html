#!/usr/bin/env python3
"""Petit serveur pour le site généré, avec envoi vers Kindle en un clic.

Usage :
    python3 serve.py site                # http://localhost:8000
    python3 serve.py site --host 0.0.0.0 # accessible depuis le réseau local

Sans configuration SMTP, il sert simplement les fichiers (et la lecture des
EPUB dans le navigateur fonctionne). Pour activer le bouton « Envoyer sur
Kindle » en un clic, définissez ces variables d'environnement :

    SMTP_HOST       ex. smtp.gmail.com
    SMTP_PORT       587 par défaut (STARTTLS) ; 465 => SSL
    SMTP_USER       identifiant du compte
    SMTP_PASSWORD   mot de passe (pour Gmail : un « mot de passe d'application »)
    SMTP_SECURITY   starttls (défaut), ssl (défaut si port 465) ou none
    SMTP_FROM       adresse d'expédition (défaut : SMTP_USER). Elle doit être
                    dans la liste des e-mails approuvés du compte Amazon.

Par sécurité, le serveur n'envoie qu'à des adresses @kindle.com et
uniquement des fichiers du dossier books/ du site.
"""

from __future__ import annotations

import argparse
import functools
import json
import mimetypes
import os
import re
import smtplib
import sys
from email.message import EmailMessage
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KINDLE_DOMAINS = ("kindle.com", "free.kindle.com", "kindle.cn")
KINDLE_FORMATS = {"EPUB", "PDF", "DOCX", "DOC", "RTF", "TXT", "HTML", "HTM"}
MAX_SIZE = 50 * 1024 * 1024
EMAIL_RE = re.compile(r"^[^@\s<>,;]+@([A-Za-z0-9.-]+)$")


def smtp_settings() -> dict | None:
    host = os.environ.get("SMTP_HOST")
    if not host:
        return None
    user = os.environ.get("SMTP_USER", "")
    port = int(os.environ.get("SMTP_PORT", "587"))
    return {
        "host": host,
        "port": port,
        "security": os.environ.get("SMTP_SECURITY",
                                   "ssl" if port == 465 else "starttls").lower(),
        "user": user,
        "password": os.environ.get("SMTP_PASSWORD", ""),
        "from": os.environ.get("SMTP_FROM", user),
    }


def send_mail(cfg: dict, to: str, path: Path, title: str) -> None:
    msg = EmailMessage()
    msg["From"] = cfg["from"]
    msg["To"] = to
    msg["Subject"] = title
    msg.set_content(f"{title}\n\nEnvoyé depuis la bibliothèque partagée.")
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix.lower() == ".epub":
        ctype = "application/epub+zip"
    maintype, subtype = ctype.split("/", 1)
    msg.add_attachment(path.read_bytes(), maintype=maintype,
                       subtype=subtype, filename=path.name)

    if cfg["security"] == "ssl":
        server = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=60)
    else:
        server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=60)
        if cfg["security"] != "none":
            server.starttls()
    with server:
        if cfg["user"]:
            server.login(cfg["user"], cfg["password"])
        server.send_message(msg)


class Handler(SimpleHTTPRequestHandler):
    smtp: dict | None = None

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0].endswith("/api/config"):
            return self._json(200, {"smtp": bool(self.smtp),
                                    "from": (self.smtp or {}).get("from", "")})
        return super().do_GET()

    def do_POST(self):
        if not self.path.split("?")[0].endswith("/api/send-to-kindle"):
            return self._json(404, {"error": "Introuvable"})
        if not self.smtp:
            return self._json(400, {"error": "SMTP non configuré sur le serveur."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 10_000:
                raise ValueError
            req = json.loads(self.rfile.read(length))
            book_id = int(req["book_id"])
            fmt = str(req["format"]).upper()
            to = str(req["to"]).strip()
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"error": "Requête invalide."})

        m = EMAIL_RE.match(to)
        if not m or not m.group(1).lower().endswith(KINDLE_DOMAINS):
            return self._json(400, {"error": "L'adresse doit être une adresse "
                                             "Kindle (…@kindle.com)."})
        if fmt not in KINDLE_FORMATS:
            return self._json(400, {"error": f"Format {fmt} non accepté par Kindle."})

        folder = Path(self.directory) / "books" / str(book_id)
        files = [p for p in folder.glob("*") if p.suffix.lower() == "." + fmt.lower()]
        if not files:
            return self._json(404, {"error": "Fichier introuvable."})
        path = files[0]
        if path.stat().st_size > MAX_SIZE:
            return self._json(400, {"error": "Fichier trop gros pour un e-mail "
                                             "(50 Mo max). Utilisez amazon.fr/sendtokindle."})
        try:
            send_mail(self.smtp, to, path, path.stem)
        except Exception as e:  # noqa: BLE001 - on renvoie l'erreur à l'écran
            self.log_error("Envoi échoué : %r", e)
            return self._json(502, {"error": f"Le serveur e-mail a refusé l'envoi : {e}"})
        self.log_message("Envoyé %s à %s", path.name, to)
        return self._json(200, {"ok": True, "from": self.smtp["from"]})


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Sert le site généré par calibre2html.py.")
    p.add_argument("site", nargs="?", type=Path, default=Path("site"))
    p.add_argument("--host", default="127.0.0.1",
                   help="127.0.0.1 (défaut, cette machine seulement) ou 0.0.0.0 (réseau local)")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)

    if not (args.site / "index.html").is_file():
        sys.exit(f"Erreur : {args.site}/index.html introuvable. "
                 "Lancez d'abord calibre2html.py.")
    Handler.smtp = smtp_settings()
    mimetypes.add_type("application/epub+zip", ".epub")
    handler = functools.partial(Handler, directory=str(args.site.resolve()))
    httpd = ThreadingHTTPServer((args.host, args.port), handler)
    shown = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    print(f"Bibliothèque disponible sur http://{shown}:{args.port}/")
    print("Envoi Kindle : " + (f"activé (expéditeur {Handler.smtp['from']})"
                               if Handler.smtp else
                               "désactivé (pas de SMTP_HOST) – le site affichera la marche à suivre"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
