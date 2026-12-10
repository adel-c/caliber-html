#!/usr/bin/env python3
"""Génère un site HTML statique à partir d'une bibliothèque Calibre.

Usage :
    python3 calibre2html.py "/chemin/vers/Calibre Library" -o site

Le dossier produit (par défaut ``site/``) est autonome : il contient
``index.html``, les couvertures et les fichiers des livres. On peut
l'ouvrir directement dans un navigateur, le zipper pour le partager,
ou le déposer sur n'importe quel hébergement web statique.

Aucune dépendance : uniquement la bibliothèque standard de Python 3.8+.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import shutil
import sqlite3
import sys
import unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"

# Formats que Kindle accepte par e-mail (Send to Kindle), par ordre de préférence.
KINDLE_FORMATS = ["EPUB", "PDF", "DOCX", "DOC", "RTF", "TXT", "HTML", "HTM"]


# --------------------------------------------------------------------------
# Nettoyage des descriptions (Calibre stocke du HTML dans la table comments)
# --------------------------------------------------------------------------

class _Sanitizer(HTMLParser):
    ALLOWED = {"p", "br", "b", "strong", "i", "em", "u", "ul", "ol", "li",
               "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "a", "span",
               "div", "sup", "sub", "hr"}
    VOID = {"br", "hr"}
    DROP_CONTENT = {"script", "style", "iframe", "object", "embed"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.DROP_CONTENT:
            self._skip += 1
            return
        if self._skip or tag not in self.ALLOWED:
            return
        if tag == "a":
            href = dict(attrs).get("href") or ""
            if re.match(r"^(https?:|mailto:)", href, re.I):
                self.out.append(
                    f'<a href="{html.escape(href)}" target="_blank" rel="noopener">')
            else:
                self.out.append("<a>")
        else:
            self.out.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in self.DROP_CONTENT:
            self._skip = max(0, self._skip - 1)
            return
        if self._skip or tag not in self.ALLOWED or tag in self.VOID:
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(html.escape(data))


def sanitize_html(text: str | None) -> str:
    if not text:
        return ""
    if "<" not in text:  # texte brut : on garde les retours à la ligne
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        return "".join(
            "<p>" + html.escape(p).replace("\n", "<br>") + "</p>" for p in paras)
    s = _Sanitizer()
    s.feed(text)
    s.close()
    return "".join(s.out)


# --------------------------------------------------------------------------
# Lecture de metadata.db
# --------------------------------------------------------------------------

def _many(con, sql, book_id):
    return [r[0] for r in con.execute(sql, (book_id,))]


def _has_table(con, name):
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone() is not None


def read_library(library: Path) -> list[dict]:
    db = library / "metadata.db"
    if not db.is_file():
        sys.exit(f"Erreur : {db} introuvable. Indiquez le dossier de la "
                 "bibliothèque Calibre (celui qui contient metadata.db).")

    # Ouverture en lecture seule pour ne jamais modifier la base Calibre.
    uri = db.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    has_langs = _has_table(con, "books_languages_link")
    has_ids = _has_table(con, "identifiers")

    books = []
    rows = con.execute(
        "SELECT id, title, sort, author_sort, path, has_cover, pubdate, "
        "timestamp, series_index FROM books ORDER BY sort COLLATE NOCASE")
    for b in rows:
        bid = b["id"]
        authors = _many(con,
            "SELECT a.name FROM authors a JOIN books_authors_link l "
            "ON a.id = l.author WHERE l.book = ? ORDER BY l.id", bid)
        series = con.execute(
            "SELECT s.name FROM series s JOIN books_series_link l "
            "ON s.id = l.series WHERE l.book = ?", (bid,)).fetchone()
        tags = _many(con,
            "SELECT t.name FROM tags t JOIN books_tags_link l "
            "ON t.id = l.tag WHERE l.book = ? ORDER BY t.name", bid)
        publisher = con.execute(
            "SELECT p.name FROM publishers p JOIN books_publishers_link l "
            "ON p.id = l.publisher WHERE l.book = ?", (bid,)).fetchone()
        rating = con.execute(
            "SELECT r.rating FROM ratings r JOIN books_ratings_link l "
            "ON r.id = l.rating WHERE l.book = ?", (bid,)).fetchone()
        comment = con.execute(
            "SELECT text FROM comments WHERE book = ?", (bid,)).fetchone()
        languages = _many(con,
            "SELECT g.lang_code FROM languages g JOIN books_languages_link l "
            "ON g.id = l.lang_code WHERE l.book = ? ORDER BY l.item_order",
            bid) if has_langs else []
        identifiers = {r[0]: r[1] for r in con.execute(
            "SELECT type, val FROM identifiers WHERE book = ?", (bid,))
        } if has_ids else {}

        formats = []
        for d in con.execute(
                "SELECT format, name, uncompressed_size FROM data "
                "WHERE book = ? ORDER BY format", (bid,)):
            fmt = d["format"].upper()
            src = library / b["path"] / f"{d['name']}.{fmt.lower()}"
            if src.is_file():
                formats.append({"format": fmt, "src": src,
                                "size": src.stat().st_size})

        pubdate = b["pubdate"] or ""
        year = pubdate[:4] if pubdate[:4].isdigit() and pubdate[:4] > "0101" else ""

        books.append({
            "id": bid,
            "title": b["title"],
            "sort": b["sort"] or b["title"],
            "authors": authors,
            "author_sort": b["author_sort"] or "",
            "series": series[0] if series else "",
            "series_index": b["series_index"] if series else None,
            "tags": tags,
            "publisher": publisher[0] if publisher else "",
            "rating": (rating[0] / 2) if rating and rating[0] else None,
            "languages": languages,
            "identifiers": identifiers,
            "year": year,
            "added": (b["timestamp"] or "")[:10],
            "description": sanitize_html(comment[0] if comment else ""),
            "cover_src": (library / b["path"] / "cover.jpg")
                         if b["has_cover"] else None,
            "formats": formats,
        })
    con.close()
    return books


# --------------------------------------------------------------------------
# Dédoublonnage
# --------------------------------------------------------------------------

def _norm(text: str) -> str:
    """Minuscules, sans accents ni ponctuation : « L'Étranger » -> « l etranger »."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _book_key(b: dict) -> tuple:
    # Mots du nom triés : « Dumas, Alexandre » == « Alexandre Dumas ».
    authors = sorted(" ".join(sorted(_norm(a).split())) for a in b["authors"])
    return (_norm(b["title"]), tuple(authors))


def _quality(b: dict) -> tuple:
    """Plus c'est grand, meilleur est l'exemplaire à garder."""
    fmts = {f["format"] for f in b["formats"]}
    return ("EPUB" in fmts,
            bool(b["cover_src"] and b["cover_src"].is_file()),
            len(b["description"]),
            len(fmts),
            -b["id"])


def deduplicate(books: list[dict]) -> tuple[list[dict], int]:
    """Fusionne les livres de même titre et mêmes auteurs.

    On garde l'exemplaire qui a un EPUB (puis : couverture, description,
    nombre de formats). Les formats qu'il n'a pas sont repris des doublons,
    les métadonnées manquantes (série, tags, éditeur…) aussi.
    """
    groups: dict[tuple, list[dict]] = {}
    for b in books:
        groups.setdefault(_book_key(b), []).append(b)
    result, removed = [], 0
    for b in books:
        group = groups.get(_book_key(b))
        if not group or b is not group[0]:
            continue  # déjà traité avec le premier du groupe
        best = max(group, key=_quality)
        others = sorted((x for x in group if x is not best),
                        key=_quality, reverse=True)
        have = {f["format"] for f in best["formats"]}
        for o in others:
            for f in o["formats"]:
                if f["format"] not in have:
                    best["formats"].append(f)
                    have.add(f["format"])
            for k in ("series", "series_index", "publisher", "rating", "year",
                      "description", "cover_src"):
                if not best[k] and o[k]:
                    best[k] = o[k]
            for k in ("tags", "languages"):
                best[k] = best[k] + [v for v in o[k] if v not in best[k]]
            best["identifiers"] = {**o["identifiers"], **best["identifiers"]}
        best["formats"].sort(key=lambda f: f["format"])
        removed += len(others)
        result.append(best)
    return result, removed


# --------------------------------------------------------------------------
# Génération du site
# --------------------------------------------------------------------------

def _safe_name(text: str, maxlen: int = 80) -> str:
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", text).strip(" .")
    return (text[:maxlen].rstrip(" .") or "livre")


def _url(rel: str) -> str:
    """Chemin relatif -> URL relative (espaces, accents… encodés)."""
    from urllib.parse import quote
    return "/".join(quote(part) for part in rel.split("/"))


def _place(src: Path, dest: Path, mode: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() or dest.is_symlink():
        if mode == "copy" and dest.is_file() and not dest.is_symlink() \
                and dest.stat().st_size == src.stat().st_size \
                and dest.stat().st_mtime >= src.stat().st_mtime:
            return  # déjà à jour : génération incrémentale
        dest.unlink()
    if mode == "symlink":
        os.symlink(src.resolve(), dest)
    elif mode == "hardlink":
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)
    else:
        shutil.copy2(src, dest)


def _write_reader_data(src: Path, dest: Path) -> None:
    """Enregistre l'EPUB sous forme de script JS (base64).

    Un navigateur interdit de lire un fichier local via fetch() quand la page
    est ouverte en file://, mais autorise <script src>. Le lecteur charge donc
    ce script, qui lui passe le contenu de l'EPUB : ça marche partout, avec
    ou sans serveur. Le bouton « Télécharger » reconstitue le fichier .epub
    à partir de ce même script.
    """
    if dest.is_file() and dest.stat().st_mtime >= src.stat().st_mtime:
        return  # déjà à jour
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = base64.b64encode(src.read_bytes()).decode("ascii")
    dest.write_text(f'epubData("{data}");\n', encoding="ascii")


def build_site(library: Path, out: Path, title: str, mode: str,
               dedup: bool = True) -> int:
    books = read_library(library)
    if dedup:
        books, removed = deduplicate(books)
        if removed:
            print(f"{removed} doublon(s) fusionné(s) (même titre et mêmes auteurs).")
    out.mkdir(parents=True, exist_ok=True)

    data = []
    for b in books:
        folder = f"books/{b['id']}"
        base = _safe_name(
            f"{b['title']} - {', '.join(b['authors'])}" if b["authors"]
            else b["title"])
        entry = {k: v for k, v in b.items()
                 if k not in ("cover_src", "formats")}
        entry["cover"] = None
        if b["cover_src"] and b["cover_src"].is_file():
            _place(b["cover_src"], out / folder / "cover.jpg", mode)
            entry["cover"] = _url(f"{folder}/cover.jpg")
        entry["formats"] = []
        entry["reader"] = None
        for f in b["formats"]:
            ext = f["format"].lower()
            rel = f"{folder}/{base}.{ext}"
            if f["format"] == "EPUB":
                # L'EPUB n'est stocké qu'une fois, en JS : il sert à la fois au
                # lecteur et au téléchargement (reconstitué par le navigateur).
                js = f"{folder}/epub.js"
                _write_reader_data(f["src"], out / js)
                if (out / rel).is_file() or (out / rel).is_symlink():
                    (out / rel).unlink()  # copie laissée par une ancienne version
                entry["reader"] = _url(js)
                url, embedded = _url(js), True
            else:
                _place(f["src"], out / rel, mode)
                url, embedded = _url(rel), False
            entry["formats"].append({
                "format": f["format"],
                "url": url,
                "embedded": embedded,
                "file": f"{base}.{ext}",
                "size": f["size"],
            })
        kindle = next((f["format"] for fmt in KINDLE_FORMATS
                       for f in entry["formats"] if f["format"] == fmt), None)
        entry["kindle_format"] = kindle
        data.append(entry)

    # Supprime les livres retirés de Calibre depuis la dernière génération.
    keep = {str(b["id"]) for b in books}
    if (out / "books").is_dir():
        for d in (out / "books").iterdir():
            if d.is_dir() and d.name.isdigit() and d.name not in keep:
                shutil.rmtree(d)

    payload = json.dumps({
        "title": title,
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "books": data,
    }, ensure_ascii=False)
    # Empêche de fermer la balise <script> depuis les données.
    payload = payload.replace("</", "<\\/")

    page = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{TITLE}}", html.escape(title))
    page = page.replace("{{CSS}}", (TEMPLATES / "style.css").read_text(encoding="utf-8"))
    page = page.replace("{{JS}}", (TEMPLATES / "app.js").read_text(encoding="utf-8"))
    page = page.replace("{{DATA}}", payload)
    (out / "index.html").write_text(page, encoding="utf-8")
    if (out / "reader").is_dir():
        shutil.rmtree(out / "reader")  # retire les fichiers d'anciennes versions
    shutil.copytree(TEMPLATES / "reader", out / "reader")
    # Anciennes versions : lecteur à la racine du site.
    if (out / "reader.html").is_file():
        (out / "reader.html").unlink()
    if (out / "vendor").is_dir():
        shutil.rmtree(out / "vendor")
    return len(data)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(
        description="Génère un site HTML statique à partir d'une "
                    "bibliothèque Calibre.")
    p.add_argument("library", type=Path,
                   help="dossier de la bibliothèque Calibre (contient metadata.db)")
    p.add_argument("-o", "--output", type=Path, default=Path("site"),
                   help="dossier de sortie (défaut : ./site)")
    p.add_argument("-t", "--title", default="Ma bibliothèque",
                   help="titre affiché en haut de la page")
    p.add_argument("--mode", choices=["copy", "hardlink", "symlink"],
                   default="copy",
                   help="copy (défaut, dossier autonome à partager), "
                        "hardlink (pas de place en plus, même disque) ou "
                        "symlink (usage sur la même machine uniquement)")
    p.add_argument("--keep-duplicates", action="store_true",
                   help="ne pas fusionner les livres de même titre et mêmes "
                        "auteurs (par défaut ils sont fusionnés, en gardant "
                        "l'exemplaire qui a un EPUB)")
    args = p.parse_args(argv)

    library = args.library.expanduser()
    out = args.output.expanduser()
    if out.resolve() == library.resolve():
        sys.exit("Erreur : le dossier de sortie ne peut pas être la bibliothèque.")
    n = build_site(library, out, args.title, args.mode, dedup=not args.keep_duplicates)
    print(f"{n} livre(s) exporté(s) dans {out.resolve()}")
    print(f"Ouvrez {(out / 'index.html').resolve()} dans un navigateur.")


if __name__ == "__main__":
    main()
