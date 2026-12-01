#!/usr/bin/env python3
"""Pretvara Njuškalo XML Top Alata u XML za Index Oglase.

Izvor:  https://top-alati.hr/njuskalo/njuskalo.xml (aplikacija za web shop ga osvježava svaku noć)
Cilj:   specifikacija Index Oglasi XML v1.0 (rujan 2025), polja original_id, category_id, title,
        description, price, webshopLink, location_id, youtubeUrl, image_list.

Index ne pušta poveznice, web adrese ni e-mail u opisu oglasa, pa ih skripta miče.
Index oglas kojeg nema u datoteci označi kao prodan. Zato skripta odbija objaviti datoteku
koja ima osjetno manje artikala od prošle (zaštita od praznog ili prekinutog izvora).

Pokretanje:  python feed/build_index_xml.py --out public [--src datoteka_ili_url] [--prev stanje.json]
Samo standardna Python biblioteka.
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

SRC_URL = "https://top-alati.hr/njuskalo/njuskalo.xml"
LOCATION_ID = "4838"      # Prelog, lokacije.xlsx > HRVATSKA - Gradovi
FALLBACK_CAT = 7300       # Strojevi i alati > Ostali strojevi i alati
MAX_IMAGES = 20
MIN_ITEMS = 1000          # ispod ovoga izvor je sigurno neispravan
MIN_RATIO = 0.80          # najmanje 80 % artikala prošlog uspješnog pokretanja
IMG_OK = re.compile(r"^https?://\S+\.(?:jpe?g|png)(?:\?\S*)?$", re.I)

HERE = os.path.dirname(os.path.abspath(__file__))

# Ciljane zamjene prije općeg čišćenja (rečenica ostaje čitljiva).
SPECIFIC = [
    (re.compile(r"sljedeći formular:\s*https?://garantie\.scheppach\.com\S*", re.I),
     "Scheppachov obrazac za garanciju."),
    (re.compile(r"\s*E-pošta:\s*[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I), ""),
    (re.compile(r"\s*•\s*top-alati\.hr\b", re.I), ""),
    (re.compile(r"\bna top-bageri\.hr\b", re.I), "na stranici Top Bageri"),
    (re.compile(r"\bna top-alati\.hr\b", re.I), "u našoj web trgovini"),
    (re.compile(r"Saznajte više o leasingu\s*→\s*"), ""),
]
GENERIC = [
    re.compile(r"https?://\S+", re.I),
    re.compile(r"\bwww\.\S+", re.I),
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    re.compile(r"\b[\w-]+\.(?:hr|com|si|eu|de|pl|it|net|org|at|ba|rs)\b", re.I),
]


def clean_description(text):
    """Vrati (opis bez poveznica, je li išta promijenjeno)."""
    orig = text or ""
    d = orig
    for pat, rep in SPECIFIC:
        d = pat.sub(rep, d)
    for pat in GENERIC:
        d = pat.sub("", d)
    d = re.sub(r"(?<=\S)(Tel:)", r"\n\1", d)          # "0293Tel:" -> novi redak
    lines = [re.sub(r"[ \t]{2,}", " ", ln).rstrip() for ln in d.split("\n")]
    lines = [ln for ln in lines if ln.strip() not in {"•", "-", "→"}]
    d = "\n".join(lines).strip()
    d = re.sub(r"\n{3,}", "\n\n", d)
    return d, d != orig.strip()


def load_mapping(path):
    m = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            m[row["njuskalo_id"].strip()] = int(row["index_id"])
    return m


def load_valid_index_ids(path):
    with open(path, encoding="utf-8") as f:
        return {int(r["index_id"]) for r in csv.DictReader(f, delimiter=";")}


def load_exclude(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {ln.split("#")[0].strip() for ln in f if ln.split("#")[0].strip()}


def read_source(src):
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 (compatible; IndexXmlFeed/1.0)"})
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.read()
    with open(src, "rb") as f:
        return f.read()


def text_of(el, tag):
    v = el.findtext(tag)
    return v.strip() if v else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=SRC_URL)
    ap.add_argument("--out", default="public")
    ap.add_argument("--prev", default=None, help="stanje.json prošlog uspješnog pokretanja")
    a = ap.parse_args()

    mapping = load_mapping(os.path.join(HERE, "kategorije_njuskalo_index.csv"))
    valid = load_valid_index_ids(os.path.join(HERE, "index_kategorije.csv"))
    exclude = load_exclude(os.path.join(HERE, "iskljuci.txt"))
    bad = sorted({v for v in mapping.values() if v not in valid} | ({FALLBACK_CAT} - valid))
    if bad:
        sys.exit(f"GREŠKA: tablica kategorija ima nevažeće Indexove ID-jeve: {bad}")

    raw = read_source(a.src)
    src_root = ET.fromstring(raw)
    src_items = src_root.findall("ad_item")

    out_root = ET.Element("ad_list")
    seen = set()
    stats = {"neprepoznate_kategorije": {}, "iskljuceno": [], "bez_obaveznog_polja": [],
             "duplikati": [], "slike_preskocene": 0, "opisi_ocisceni": 0, "bez_slike": 0}
    for it in src_items:
        oid = text_of(it, "original_id")
        if oid in exclude:
            stats["iskljuceno"].append(oid)
            continue
        if oid in seen:
            stats["duplikati"].append(oid)
            continue
        title = text_of(it, "title")[:100]
        price = text_of(it, "price")
        link = text_of(it, "webshopLink")
        desc, changed = clean_description(it.findtext("description") or "")
        try:
            float(price)
        except ValueError:
            price = ""
        if not (oid and title and desc and price and link):
            stats["bez_obaveznog_polja"].append(oid)
            continue
        nj_cat = text_of(it, "category_id")
        cat = mapping.get(nj_cat)
        if cat is None:
            stats["neprepoznate_kategorije"][nj_cat] = stats["neprepoznate_kategorije"].get(nj_cat, 0) + 1
            cat = FALLBACK_CAT
        if changed:
            stats["opisi_ocisceni"] += 1

        ad = ET.SubElement(out_root, "ad_item")
        for tag, val in (("original_id", oid), ("category_id", str(cat)), ("title", title),
                         ("description", desc), ("price", price), ("webshopLink", link),
                         ("location_id", LOCATION_ID)):
            ET.SubElement(ad, tag).text = val
        yt = text_of(it, "youtubeUrl") or text_of(it, "youtube_url")
        if yt and re.match(r"^https?://(www\.)?(youtube\.com|youtu\.be)/", yt):
            ET.SubElement(ad, "youtubeUrl").text = yt
        imgs = [i.text.strip() for i in it.iter("image") if i.text and i.text.strip()]
        good = [u for u in imgs if IMG_OK.match(u)][:MAX_IMAGES]
        stats["slike_preskocene"] += len(imgs) - len(good)
        if good:
            il = ET.SubElement(ad, "image_list")
            for u in good:
                ET.SubElement(il, "image").text = u
        else:
            stats["bez_slike"] += 1
        seen.add(oid)

    count = len(seen)
    prev_count = None
    if a.prev and os.path.exists(a.prev):
        with open(a.prev, encoding="utf-8") as f:
            prev_count = json.load(f).get("artikala_u_index_xml")
    if count < MIN_ITEMS:
        sys.exit(f"GREŠKA: samo {count} artikala (izvor {len(src_items)}). Datoteka se ne objavljuje.")
    if prev_count and count < MIN_RATIO * prev_count:
        sys.exit(f"GREŠKA: {count} artikala, prošli put {prev_count}. Pad veći od 20 %, datoteka se ne objavljuje.")

    os.makedirs(a.out, exist_ok=True)
    ET.indent(out_root, space="  ")
    ET.ElementTree(out_root).write(os.path.join(a.out, "index.xml"), encoding="UTF-8", xml_declaration=True)

    summary = {
        "vrijeme_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "izvor": a.src if re.match(r"^https?://", a.src) else os.path.basename(a.src),
        "artikala_u_izvoru": len(src_items),
        "artikala_u_index_xml": count,
        "prosli_put": prev_count,
        "iskljuceno": stats["iskljuceno"],
        "bez_obaveznog_polja": stats["bez_obaveznog_polja"],
        "duplikati": stats["duplikati"],
        "neprepoznate_kategorije": stats["neprepoznate_kategorije"],
        "opisi_ocisceni": stats["opisi_ocisceni"],
        "slike_preskocene": stats["slike_preskocene"],
        "bez_slike": stats["bez_slike"],
    }
    with open(os.path.join(a.out, "stanje.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, "index.html"), "w", encoding="utf-8") as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Index XML</title>'
                f'<p>Top Alati, XML za Index Oglase: <a href="index.xml">index.xml</a> '
                f'({count} artikala, {summary["vrijeme_utc"]}). <a href="stanje.json">stanje.json</a></p>')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
