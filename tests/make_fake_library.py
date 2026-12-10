#!/usr/bin/env python3
"""Crée une petite bibliothèque Calibre factice (même schéma que Calibre)
pour tester calibre2html.py sans avoir Calibre :
    python3 tests/make_fake_library.py /tmp/FakeLibrary
"""
import sqlite3
import sys
import zipfile
from pathlib import Path

SCHEMA = """
CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT, sort TEXT, timestamp TIMESTAMP,
  pubdate TIMESTAMP, series_index REAL DEFAULT 1.0, author_sort TEXT, isbn TEXT DEFAULT '',
  lccn TEXT DEFAULT '', path TEXT NOT NULL DEFAULT '', flags INTEGER DEFAULT 1, uuid TEXT,
  has_cover BOOL DEFAULT 0, last_modified TIMESTAMP);
CREATE TABLE authors (id INTEGER PRIMARY KEY, name TEXT, sort TEXT, link TEXT DEFAULT '');
CREATE TABLE books_authors_link (id INTEGER PRIMARY KEY, book INTEGER, author INTEGER);
CREATE TABLE series (id INTEGER PRIMARY KEY, name TEXT, sort TEXT, link TEXT DEFAULT '');
CREATE TABLE books_series_link (id INTEGER PRIMARY KEY, book INTEGER, series INTEGER);
CREATE TABLE tags (id INTEGER PRIMARY KEY, name TEXT, link TEXT DEFAULT '');
CREATE TABLE books_tags_link (id INTEGER PRIMARY KEY, book INTEGER, tag INTEGER);
CREATE TABLE publishers (id INTEGER PRIMARY KEY, name TEXT, sort TEXT, link TEXT DEFAULT '');
CREATE TABLE books_publishers_link (id INTEGER PRIMARY KEY, book INTEGER, publisher INTEGER);
CREATE TABLE ratings (id INTEGER PRIMARY KEY, rating INTEGER, link TEXT DEFAULT '');
CREATE TABLE books_ratings_link (id INTEGER PRIMARY KEY, book INTEGER, rating INTEGER);
CREATE TABLE languages (id INTEGER PRIMARY KEY, lang_code TEXT, link TEXT DEFAULT '');
CREATE TABLE books_languages_link (id INTEGER PRIMARY KEY, book INTEGER, lang_code INTEGER, item_order INTEGER DEFAULT 0);
CREATE TABLE comments (id INTEGER PRIMARY KEY, book INTEGER, text TEXT);
CREATE TABLE identifiers (id INTEGER PRIMARY KEY, book INTEGER, type TEXT DEFAULT 'isbn', val TEXT);
CREATE TABLE data (id INTEGER PRIMARY KEY, book INTEGER, format TEXT, uncompressed_size INTEGER, name TEXT);
"""

JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbfcffd9")


def epub(path, title, author):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("content.opf", f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">x</dc:identifier><dc:title>{title}</dc:title><dc:creator>{author}</dc:creator><dc:language>fr</dc:language></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/><item id="css" href="style.css" media-type="text/css"/><item id="img" href="img.jpg" media-type="image/jpeg"/></manifest><spine><itemref idref="c1"/></spine></package>')
        z.writestr("nav.xhtml", '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol><li><a href="c1.xhtml">Chapitre 1</a></li></ol></nav></body></html>')
        z.writestr("style.css", "h1 { color: rgb(170, 0, 0); }")
        z.writestr("img.jpg", JPEG)
        z.writestr("c1.xhtml", f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>{title}</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body><h1>{title}</h1><a id="ancre"/><p><img src="img.jpg" alt="" style="width:20px"/></p>' + "<p>Il était une fois…</p>" * 200 + "</body></html>")

def cover(path, color):
    # JPEG minimal via PPM->? On évite toute dépendance : petit SVG renommé ne marche pas,
    # donc on écrit un vrai JPEG 1x1 encodé à la main (gris).
    path.write_bytes(JPEG)

BOOKS = [
    # title, author, series, idx, tags, formats, cover, comment
    ("Le Comte de Monte-Cristo", "Alexandre Dumas", None, None, ["Classique", "Aventure"], ["EPUB", "PDF"], True,
     "<p>Edmond Dantès, <b>injustement</b> emprisonné…</p><script>alert(1)</script>"),
    ("Les Trois Mousquetaires", "Alexandre Dumas", "Les Mousquetaires", 1, ["Classique"], ["EPUB"], True, "Texte brut\n\nsur deux paragraphes."),
    ("Vingt ans après", "Alexandre Dumas", "Les Mousquetaires", 2, ["Classique"], ["MOBI"], False, None),
    ("L'Étranger", "Albert Camus", None, None, ["Roman"], ["EPUB", "AZW3"], True, '<p>Aujourd\'hui, maman est morte. <a href="javascript:x">x</a></p>'),
    ("Sans fichier", "Anonyme", None, None, [], [], False, None),
    # Doublons (fusionnés par calibre2html.py, en gardant l'exemplaire EPUB)
    ("Les trois mousquetaires", "Dumas, Alexandre", None, None, ["Aventure"], ["PDF"], False, None),
    ("L'etranger", "Albert Camus", None, None, [], ["MOBI"], False, "<p>Doublon sans EPUB.</p>"),
]

def main(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "metadata.db")
    con.executescript(SCHEMA)
    con.execute("INSERT INTO languages VALUES (1,'fra','')")
    con.execute("INSERT INTO publishers VALUES (1,'Gallimard','Gallimard','')")
    con.execute("INSERT INTO ratings VALUES (1,8,'')")
    authors, series, tags = {}, {}, {}
    for i, (title, author, ser, idx, tg, fmts, has_cover, comment) in enumerate(BOOKS, 1):
        aid = authors.setdefault(author, len(authors) + 1)
        con.execute("INSERT OR IGNORE INTO authors VALUES (?,?,?,'')", (aid, author, author.split()[-1] + ", " + author.split()[0]))
        path = f"{author}/{title} ({i})"
        (root / path).mkdir(parents=True, exist_ok=True)
        con.execute("INSERT INTO books (id,title,sort,timestamp,pubdate,series_index,author_sort,path,has_cover) VALUES (?,?,?,?,?,?,?,?,?)",
                    (i, title, title, f"2024-0{i}-01 10:00:00+00:00", "1844-01-01 00:00:00+00:00" if i < 4 else "0101-01-01 00:00:00+00:00",
                     idx or 1.0, author, path, int(has_cover)))
        con.execute("INSERT INTO books_authors_link (book,author) VALUES (?,?)", (i, aid))
        con.execute("INSERT INTO books_languages_link (book,lang_code) VALUES (?,1)", (i,))
        if i == 4:
            con.execute("INSERT INTO books_publishers_link (book,publisher) VALUES (4,1)")
            con.execute("INSERT INTO books_ratings_link (book,rating) VALUES (4,1)")
            con.execute("INSERT INTO identifiers (book,type,val) VALUES (4,'isbn','9782070360024')")
        if ser:
            sid = series.setdefault(ser, len(series) + 1)
            con.execute("INSERT OR IGNORE INTO series VALUES (?,?,?,'')", (sid, ser, ser))
            con.execute("INSERT INTO books_series_link (book,series) VALUES (?,?)", (i, sid))
        for t in tg:
            tid = tags.setdefault(t, len(tags) + 1)
            con.execute("INSERT OR IGNORE INTO tags VALUES (?,?,'')", (tid, t))
            con.execute("INSERT INTO books_tags_link (book,tag) VALUES (?,?)", (i, tid))
        if comment:
            con.execute("INSERT INTO comments (book,text) VALUES (?,?)", (i, comment))
        name = f"{title} - {author}"
        for f in fmts:
            fp = root / path / f"{name}.{f.lower()}"
            if f == "EPUB":
                epub(fp, title, author)
            else:
                fp.write_bytes(b"%PDF-1.4 fake" if f == "PDF" else b"fake")
            con.execute("INSERT INTO data (book,format,uncompressed_size,name) VALUES (?,?,?,?)", (i, f, fp.stat().st_size, name))
        if has_cover:
            cover(root / path / "cover.jpg", i)
    con.commit()
    print("Bibliothèque factice créée dans", root)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/FakeLibrary")
