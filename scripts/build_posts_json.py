#!/usr/bin/env python3
"""Genera blog/posts.json a partir del bloque <script id="post-meta"> de cada entrada.

Uso: python3 scripts/build_posts_json.py [carpeta_blog]
Sale con código 1 y no escribe nada si alguna entrada no cumple el formato.
"""
import datetime
import glob
import json
import os
import re
import sys
from html.parser import HTMLParser

BLOG_DIR = sys.argv[1] if len(sys.argv) > 1 else "blog"
OUTPUT = os.path.join(BLOG_DIR, "posts.json")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class MetaExtractor(HTMLParser):
    """Lee el contenido crudo del <script id="post-meta">."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.inside = False
        self.found = 0
        self.data = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "post-meta":
            self.found += 1
            self.inside = True

    def handle_endtag(self, tag):
        if tag == "script" and self.inside:
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.data.append(data)


def check_entry(path, errors):
    """Devuelve el dict de la entrada o None si hay errores (se añaden a errors)."""
    name = os.path.basename(path)
    slug_expected = os.path.splitext(name)[0]
    with open(path, encoding="utf-8") as f:
        text = f.read()

    parser = MetaExtractor()
    parser.feed(text)
    if parser.found == 0:
        errors.append(f"{name}: falta el bloque <script id=\"post-meta\">.")
        return None
    if parser.found > 1:
        errors.append(f"{name}: hay más de un bloque post-meta.")
        return None

    try:
        meta = json.loads("".join(parser.data))
    except json.JSONDecodeError as exc:
        errors.append(f"{name}: el bloque post-meta no es JSON válido ({exc.msg}, línea {exc.lineno}).")
        return None

    problems = []
    if not isinstance(meta, dict):
        errors.append(f"{name}: el bloque post-meta debe ser un objeto.")
        return None

    slug = meta.get("slug")
    if slug != slug_expected:
        problems.append(f"slug «{slug}» no coincide con el nombre del archivo «{slug_expected}».")
    elif not SLUG_RE.match(slug):
        problems.append(f"slug «{slug}» tiene caracteres no válidos.")
    if meta.get("url") != f"/blog/{slug_expected}.html":
        problems.append(f"url debe ser «/blog/{slug_expected}.html».")

    date = meta.get("date")
    if not isinstance(date, str) or not DATE_RE.match(date):
        problems.append("date debe tener formato AAAA-MM-DD.")
    else:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            problems.append(f"date «{date}» no es una fecha válida.")

    read = meta.get("readMin")
    if not isinstance(read, int) or isinstance(read, bool) or read < 1:
        problems.append("readMin debe ser un entero mayor que 0.")

    cover = meta.get("cover")
    if cover is not None and not (isinstance(cover, str) and cover.strip()):
        problems.append("cover debe ser null o una ruta o URL.")

    tags = meta.get("tags")
    if not isinstance(tags, list):
        problems.append("tags debe ser una lista.")
    else:
        for i, tag in enumerate(tags):
            if not (isinstance(tag, dict) and all(
                isinstance(tag.get(k), str) and tag.get(k).strip() for k in ("slug", "es", "en")
            )):
                problems.append(f"tags[{i}] debe tener slug, es y en como texto.")

    for lang in ("es", "en"):
        block = meta.get(lang)
        if not isinstance(block, dict):
            problems.append(f"falta el bloque «{lang}».")
            continue
        for key in ("title", "excerpt"):
            if not (isinstance(block.get(key), str) and block.get(key).strip()):
                problems.append(f"{lang}.{key} está vacío o no es texto.")

    if problems:
        errors.extend(f"{name}: {p}" for p in problems)
        return None
    return meta


def main():
    files = sorted(
        p for p in glob.glob(os.path.join(BLOG_DIR, "*.html"))
        if os.path.basename(p) != "index.html"
    )
    errors = []
    posts = []
    for path in files:
        entry = check_entry(path, errors)
        if entry:
            posts.append(entry)

    seen = set()
    for post in posts:
        if post["slug"] in seen:
            errors.append(f"slug duplicado: «{post['slug']}».")
        seen.add(post["slug"])

    if errors:
        print("No se generó posts.json. Corrige estos errores:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    out = json.dumps(posts, ensure_ascii=False, indent=2) + "\n"
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"posts.json: {len(posts)} entradas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
