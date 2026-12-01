# Top Alati: XML za Index Oglase

Svaku noć složi datoteku za automatski uvoz oglasa na Index Oglase iz Njuškalo izvoza web trgovine
top-alati.hr i objavi je na stalnoj adresi:

**https://topivan.github.io/top-alati-index-oglasi/index.xml**

Stanje zadnjeg pokretanja: `stanje/zadnje_pokretanje.json` (broj artikala, isključeni, očišćeni opisi).

## Kako radi

1. GitHub Actions (`.github/workflows/index-xml.yml`) pokreće se svaki dan u 04:30 UTC, nakon noćnog
   osvježavanja `https://top-alati.hr/njuskalo/njuskalo.xml`.
2. `feed/build_index_xml.py` prevodi Njuškalove kategorije u Indexove (`feed/kategorije_njuskalo_index.csv`),
   stavlja lokaciju Prelog (4838), miče polja koja Index ne zna i iz opisa miče web adrese i e-mail
   (Index ih ne dopušta u oglasu).
3. Datoteka se objavljuje na GitHub Pages. Index je preuzima sam jednom dnevno.

Format: specifikacija Index Oglasi XML v1.0, rujan 2025 (Index, 23.11.2026.).

## Zaštita

Index oglas kojeg nema u datoteci označi kao prodan. Zato se datoteka **ne objavljuje** ako ima manje od
1.000 artikala ili 20 % manje nego prošli put; na adresi tada ostaje prethodna datoteka, a pokretanje
na GitHubu je crveno.

## Promjene

- **Kategorija:** redak u `feed/kategorije_njuskalo_index.csv` (Indexovi ID-jevi su u `feed/index_kategorije.csv`).
  Nova Njuškalova kategorija koje nema u tablici ide u 7300 Ostali strojevi i alati i zapisuje se u stanje.
- **Artikl koji ne ide na Index:** `original_id` u `feed/iskljuci.txt`.
- Svaka promjena u `feed/` odmah pokreće novo slaganje.

Vlasnik: Autoset Turek d.o.o. (Top Alati). Dokumentacija: repo Top-Alati-standardi,
`Webshop NETIS/Feedovi/Index oglasi/`.
