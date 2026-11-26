#!/usr/bin/env python3
"""Generator stopek e-mail Piotra.

  python3 stopki.py                     zbuduj wszystkie stopki, sprawdz je, zapisz wynik/podglad.html
  python3 stopki.py --offline           to samo bez internetu (bez sprawdzania obrazkow i SoloDeck)
  python3 stopki.py nowa <id> "Nazwa"   zaloz nowa marke w marki/<id>/ z gotowym wzorem

Dane marki: marki/<id>/marka.json. Wyglad: marki/<id>/pelna.html i krotka.html.
Gdy marka nie ma wlasnego pliku wygladu, uzywany jest wzor z wzory/.
Bez bibliotek zewnetrznych.
"""
import html
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKI = ROOT / "marki"
WZORY = ROOT / "wzory"
WYNIK = ROOT / "wynik"
WARIANTY = [("pelna", "Pełna - nowe wiadomości"), ("krotka", "Krótka - odpowiedzi")]
LIMIT_GMAIL = 10000  # Gmail odrzuca podpis dluzszy niz 10 000 znakow
SOLODECK_API = "https://app.solodeck.pl/api/v1/signatures"
NBSP = " "


# ---------- dane ----------

def telefon_formy(klucz, numer):
    """798690557 -> kilka zapisow uzywanych w stopkach."""
    c = re.sub(r"\D", "", str(numer))[-9:]
    ladny = f"{c[:3]} {c[3:6]} {c[6:]}"
    return {
        klucz: ladny,
        f"{klucz}_nbsp": ladny.replace(" ", NBSP),
        f"{klucz}_link": f"+48{c}",
        f"{klucz}_plus": f"+48 {ladny}",
        f"{klucz}_wa": f"48{c}",
        f"{klucz}_cyfry": c,
    }


def wczytaj_marke(folder):
    m = json.loads((folder / "marka.json").read_text(encoding="utf-8"))
    wsp = json.loads((ROOT / "wspolne.json").read_text(encoding="utf-8"))
    pola = {}
    for zrodlo in (wsp, m.get("dane", {}), m.get("obrazki", {}), m.get("styl", {})):
        pola.update(zrodlo)
    for k in [k for k in pola if k.startswith(("telefon", "whatsapp"))]:
        if pola[k]:
            pola.update(telefon_formy(k, pola[k]))
    for k, v in (("czcionka", "Arial,Helvetica,sans-serif"), ("kolor_tekst", "#111111"), ("kolor_szary", "#5F6368"),
                 ("kolor_akcent", "#D7263D"), ("kolor_linia", "#DCE1E8")):
        pola.setdefault(k, v)
    pola.setdefault("kolor_link", pola["kolor_akcent"])  # kolor adresu strony; zmien, gdy akcent jest za jasny na bialym
    kolor = pola["kolor_tekst"]
    social = m.get("social", [])
    pola["social_html"] = " · ".join(
        f'<a href="{html.escape(s["url"])}" style="color:{kolor};text-decoration:none">{html.escape(s["nazwa"])}</a>'
        for s in social
    )
    m["pola"] = pola
    m["id"] = folder.name
    return m


# ---------- szablon ----------

def renderuj(szablon, pola):
    def sekcja(mt):
        znak, klucz, tresc = mt.group(1), mt.group(2), mt.group(3)
        jest = bool(pola.get(klucz))
        return tresc if (jest if znak == "#" else not jest) else ""

    out = re.sub(r"\{\{([#^])(\w+)\}\}(.*?)\{\{/\2\}\}", sekcja, szablon, flags=re.S)

    def pole(mt):
        k = mt.group(1)
        if k not in pola:
            return mt.group(0)  # zostaje widoczne, kontrola to zglosi
        v = str(pola[k])
        return v if k.endswith("_html") else html.escape(v, quote=True)

    out = re.sub(r"\{\{(\w+)\}\}", pole, out)
    out = re.sub(r"\n\s*\n+", "\n", out)
    return out.strip() + "\n"


def szablon_dla(marka, wariant):
    wlasny = MARKI / marka["id"] / f"{wariant}.html"
    if wlasny.exists():
        return wlasny.read_text(encoding="utf-8"), "własny wygląd"
    if wariant in marka.get("warianty_z_wzoru", []):
        return (WZORY / f"{wariant}.html").read_text(encoding="utf-8"), "wzór ogólny"
    return None, None


# ---------- kontrola ----------

def widoczny_tekst(kod):
    t = re.sub(r"<[^>]+>", " ", kod)
    t = html.unescape(t).replace(NBSP, " ")
    return re.sub(r"\s+", " ", t).strip()


def uprosc_kod(kod):
    k = re.sub(r'\s(target|rel)="[^"]*"', "", kod)
    k = re.sub(r'(src|data-sd-cid)="[^"]*"', "IMG", k)
    k = html.unescape(k).replace(NBSP, " ")
    k = re.sub(r"\s+", " ", k)
    k = re.sub(r">\s+<", "><", k)
    return k.strip()


def sprawdz_kod(kod):
    uwagi = []
    for brak in sorted(set(re.findall(r"\{\{[^}]*\}\}", kod))):
        uwagi.append(f"niewypełnione pole {brak}")
    if len(kod) > LIMIT_GMAIL:
        uwagi.append(f"{len(kod)} znaków - Gmail przyjmuje najwyżej {LIMIT_GMAIL}")
    if re.search(r"<(style|script|link)\b", kod, re.I):
        uwagi.append("znacznik style/script/link - programy pocztowe go wytną")
    if re.search(r'\sclass="', kod):
        uwagi.append("atrybut class - style muszą być w atrybucie style")
    for img in re.findall(r"<img\b[^>]*>", kod):
        for atr in ("src", "width", "height", "alt"):
            if not re.search(rf'\s{atr}="[^"]+"', img):
                uwagi.append(f"obrazek bez {atr}: {img[:60]}")
        src = re.search(r'src="([^"]*)"', img)
        if src and not src.group(1).startswith("https://"):
            uwagi.append(f"obrazek nie z https: {src.group(1)[:60]}")
    for href in re.findall(r'href="([^"]*)"', kod):
        if not href.startswith(("https://", "mailto:", "tel:+")):
            uwagi.append(f"dziwny link: {href[:60]}")
    return uwagi


_obrazki_cache = {}


def sprawdz_obrazek(url):
    if url in _obrazki_cache:
        return _obrazki_cache[url]
    wynik = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "stopki-kontrola"})
        with urllib.request.urlopen(req, timeout=15) as r:
            typ = r.headers.get("Content-Type", "")
            rozmiar = len(r.read())
            if not typ.startswith("image/"):
                wynik = f"to nie obrazek ({typ}): {url}"
            elif rozmiar > 200_000:
                wynik = f"ciężki obrazek ({rozmiar // 1000} KB): {url}"
    except Exception as e:  # noqa: BLE001
        wynik = f"obrazek niedostępny ({type(e).__name__}): {url}"
    _obrazki_cache[url] = wynik
    return wynik


def pobierz_solodeck():
    """Stopki zapisane w SoloDeck: {nazwa: {html, text}}. Klucz z peku kluczy, nigdy nie wypisywany."""
    try:
        klucz = subprocess.run(
            ["security", "find-generic-password", "-a", "herold", "-s", "solodeck.api_key", "-w"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        if not klucz:
            return None, "brak klucza solodeck.api_key w pęku kluczy"
        req = urllib.request.Request(SOLODECK_API, headers={"Authorization": f"Bearer {klucz}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            dane = json.load(r)
        return {s["name"]: s for s in dane.get("data", [])}, None
    except Exception as e:  # noqa: BLE001
        return None, f"SoloDeck nie odpowiada ({type(e).__name__})"


def porownaj_z_solodeck(kod, nazwa, solodeck):
    if not nazwa:
        return "nowa", "Nie ma jej jeszcze w SoloDeck"
    if solodeck is None:
        return "brak", "Nie sprawdzono z SoloDeck"
    if nazwa not in solodeck:
        return "nowa", f"W SoloDeck nie ma stopki „{nazwa}”"
    zapisana = solodeck[nazwa]["html"]
    if uprosc_kod(zapisana) == uprosc_kod(kod):
        return "ok", f"Taka sama jak „{nazwa}” w SoloDeck"
    if widoczny_tekst(zapisana) == widoczny_tekst(kod):
        return "ok", f"Tekst taki sam jak „{nazwa}” w SoloDeck (drobne różnice w kodzie)"
    return "inna", f"Różni się od „{nazwa}” w SoloDeck - wklej nową wersję"


# ---------- podglad ----------

PODGLAD = """<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Stopki e-mail - podgląd</title>
<style>
  :root { --tlo:#F3F1EC; --karta:#FFFFFF; --tekst:#16181C; --szary:#666A70; --linia:#DEDAD1; --akcent:#1F5FBF; --ok:#1E7F4D; --uwaga:#B45309; --zle:#B42318; }
  * { box-sizing:border-box; }
  body { margin:0; padding:32px 20px 64px; background:var(--tlo); color:var(--tekst); font:15px/1.5 -apple-system,"Segoe UI",Roboto,Arial,sans-serif; }
  main { max-width:860px; margin:0 auto; }
  h1 { font-size:26px; line-height:1.2; margin:0 0 6px; text-wrap:balance; }
  h2 { font-size:19px; margin:44px 0 4px; }
  .opis { color:var(--szary); margin:0 0 14px; }
  ol { margin:8px 0 0; padding-left:20px; color:var(--szary); }
  ol b { color:var(--tekst); }
  .blok { background:var(--karta); border:1px solid var(--linia); border-radius:10px; margin:14px 0 0; overflow:hidden; }
  .pasek { display:flex; flex-wrap:wrap; gap:8px 12px; align-items:center; padding:12px 16px; border-bottom:1px solid var(--linia); }
  .pasek strong { font-size:14px; }
  .stan { font-size:12.5px; padding:2px 9px; border-radius:99px; border:1px solid currentColor; }
  .stan.ok { color:var(--ok); } .stan.nowa, .stan.brak { color:var(--uwaga); } .stan.inna, .stan.blad { color:var(--zle); }
  .guziki { margin-left:auto; display:flex; gap:8px; }
  button { font:inherit; font-size:13.5px; padding:6px 12px; border-radius:7px; border:1px solid var(--linia); background:#fff; color:var(--tekst); cursor:pointer; }
  button.glowny { background:var(--tekst); border-color:var(--tekst); color:#fff; }
  button:hover { border-color:var(--tekst); }
  button:focus-visible { outline:2px solid var(--akcent); outline-offset:2px; }
  .stopka { padding:22px 20px; background:#fff; overflow-x:auto; }
  .uwagi { margin:0; padding:10px 16px 12px 34px; border-top:1px solid var(--linia); color:var(--zle); font-size:13.5px; }
  .meta { padding:8px 16px; border-top:1px solid var(--linia); color:var(--szary); font-size:12.5px; }
  textarea.schowek { position:fixed; left:-9999px; top:0; }
</style>
</head>
<body>
<main>
<h1>Stopki e-mail</h1>
<p class="opis">Zbudowane __DATA__. Każda stopka ma dwa guziki do skopiowania.</p>
<ol>
  <li><b>SoloDeck:</b> „Kopiuj kod HTML”, potem Ustawienia → Stopki → wybierz stopkę (albo nowa) → „kod HTML” → wklej → zapisz.</li>
  <li><b>Gmail i inne programy:</b> „Kopiuj stopkę”, potem Ustawienia → Podpis → wklej (Cmd+V) → zapisz.</li>
</ol>
__TRESC__
</main>
<textarea class="schowek" id="schowek" aria-hidden="true" tabindex="-1"></textarea>
<script>
function wynik(b,ok){ var t=b.textContent; b.textContent=ok?'Skopiowane':'Nie udało się - zaznacz ręcznie'; setTimeout(function(){ b.textContent=t; },1800); }
function kopiujWyglad(id,b){
  var el=document.getElementById(id), r=document.createRange(), s=window.getSelection(), ok=false;
  r.selectNodeContents(el); s.removeAllRanges(); s.addRange(r);
  try { ok=document.execCommand('copy'); } catch(e) {}
  if(ok) s.removeAllRanges();
  wynik(b,ok);
}
function kopiujKod(id,b){
  var t=document.getElementById('schowek'), ok=false;
  t.value=document.getElementById(id).value; t.select();
  try { ok=document.execCommand('copy'); } catch(e) {}
  wynik(b,ok);
}
</script>
</body>
</html>
"""


def blok_podgladu(w):
    idw = f"{w['marka']}-{w['wariant']}"
    uwagi = ""
    if w["uwagi"]:
        uwagi = '<ul class="uwagi">' + "".join(f"<li>{html.escape(u)}</li>" for u in w["uwagi"]) + "</ul>"
    kod_json = html.escape(w["kod"])
    return f"""<div class="blok">
  <div class="pasek">
    <strong>{html.escape(w['etykieta'])}</strong>
    <span class="stan {w['stan']}">{html.escape(w['stan_opis'])}</span>
    <div class="guziki">
      <button class="glowny" onclick="kopiujKod('kod-{idw}',this)">Kopiuj kod HTML</button>
      <button onclick="kopiujWyglad('st-{idw}',this)">Kopiuj stopkę</button>
    </div>
  </div>
  <div class="stopka"><div id="st-{idw}">{w['kod']}</div></div>
  {uwagi}
  <div class="meta">{w['zrodlo']} · {len(w['kod'])} znaków · plik wynik/{idw}.html</div>
  <textarea hidden readonly id="kod-{idw}">{kod_json}</textarea>
</div>"""


# ---------- komendy ----------

def zbuduj(offline=False):
    from datetime import date

    WYNIK.mkdir(exist_ok=True)
    solodeck, blad_sd = (None, "tryb bez internetu") if offline else pobierz_solodeck()
    wyniki, sekcje = [], []
    for folder in sorted(p for p in MARKI.iterdir() if (p / "marka.json").exists()):
        marka = wczytaj_marke(folder)
        bloki = []
        for wariant, etykieta in WARIANTY:
            szablon, zrodlo = szablon_dla(marka, wariant)
            if szablon is None:
                continue
            kod = renderuj(szablon, marka["pola"])
            uwagi = sprawdz_kod(kod)
            if not offline:
                for url in dict.fromkeys(re.findall(r'<img\b[^>]*\ssrc="([^"]+)"', kod)):
                    u = sprawdz_obrazek(url)
                    if u:
                        uwagi.append(u)
            stan, stan_opis = porownaj_z_solodeck(kod, marka.get("solodeck", {}).get(wariant), solodeck)
            if uwagi:
                stan = "blad"
                stan_opis = f"Do poprawy ({len(uwagi)})"
            (WYNIK / f"{marka['id']}-{wariant}.html").write_text(kod, encoding="utf-8")
            w = dict(marka=marka["id"], wariant=wariant, etykieta=etykieta, kod=kod, uwagi=uwagi,
                     stan=stan, stan_opis=stan_opis, zrodlo=zrodlo)
            wyniki.append(w)
            bloki.append(blok_podgladu(w))
        sekcje.append(f"<h2>{html.escape(marka['nazwa'])}</h2>\n" + "\n".join(bloki))
    strona = PODGLAD.replace("__DATA__", date.today().strftime("%d.%m.%Y")).replace("__TRESC__", "\n".join(sekcje))
    (WYNIK / "podglad.html").write_text(strona, encoding="utf-8")

    for w in wyniki:
        print(f"{w['marka']:<12} {w['wariant']:<7} {len(w['kod']):>5} zn.  {w['stan_opis']}")
        for u in w["uwagi"]:
            print(f"{'':<12} - {u}")
    if blad_sd:
        print(f"\nUwaga: porównanie z SoloDeck pominięte ({blad_sd}).")
    if solodeck is not None:
        znane = {n for f in MARKI.iterdir() if (f / "marka.json").exists()
                 for n in json.loads((f / "marka.json").read_text(encoding="utf-8")).get("solodeck", {}).values()}
        poza = sorted(set(solodeck) - znane)
        if poza:
            print("\nStopki w SoloDeck spoza generatora: " + ", ".join(poza))
    print(f"\nPodgląd: {WYNIK / 'podglad.html'}")
    return 1 if any(w["uwagi"] for w in wyniki) else 0


def nowa(id_marki, nazwa):
    folder = MARKI / id_marki
    if folder.exists():
        sys.exit(f"Marka {id_marki} już istnieje: {folder}")
    folder.mkdir(parents=True)
    wzor = json.loads((WZORY / "marka.json").read_text(encoding="utf-8"))
    wzor["nazwa"] = nazwa
    wzor["dane"]["firma"] = nazwa
    (folder / "marka.json").write_text(json.dumps(wzor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Założono {folder / 'marka.json'}. Uzupełnij dane i adresy obrazków, potem: python3 stopki.py")


if __name__ == "__main__":
    arg = sys.argv[1:]
    if arg[:1] == ["nowa"]:
        if len(arg) != 3:
            sys.exit('Użycie: python3 stopki.py nowa <id> "Nazwa firmy"')
        nowa(arg[1], arg[2])
    else:
        sys.exit(zbuduj(offline="--offline" in arg))
