# email-signature

Wszystkie stopki e-mail Piotra w jednym miejscu. Jeden skrypt buduje je z danych marek, sprawdza i pokazuje na jednej stronie z guzikami do kopiowania.

Uwaga: to repozytorium jest publiczne (obrazki starych stopek PDK są z niego pobierane w wysłanych już mailach). Nie wpisuj tu prywatnych adresów ani haseł.

## Jak używać

```bash
python3 stopki.py
```

Skrypt:
1. buduje stopki do folderu `wynik/` (osobny plik na każdą stopkę),
2. sprawdza je: niewypełnione pola, obrazki (czy odpowiadają w sieci), linki, limit Gmaila 10 000 znaków,
3. porównuje z tym, co jest zapisane w SoloDeck (klucz `solodeck.api_key` z pęku kluczy),
4. zapisuje `wynik/podglad.html` - otwórz w przeglądarce.

Na stronie podglądu każda stopka ma dwa guziki:
- **Kopiuj kod HTML** - do SoloDeck: Ustawienia → Stopki → wybierz stopkę (albo nowa) → „kod HTML” → wklej → zapisz.
- **Kopiuj stopkę** - do Gmaila i innych programów: Ustawienia → Podpis → wklej (Cmd+V) → zapisz.

SoloDeck nie ma zapisu stopek przez API, więc wklejenie jest ręczne. Po wklejeniu uruchom skrypt jeszcze raz - przy stopce ma być „Taka sama jak ... w SoloDeck”.

## Zmiana danych (telefon, stanowisko, liczby)

Popraw `marki/<marka>/marka.json` (albo `wspolne.json` dla imienia i nazwiska), uruchom `python3 stopki.py`. Stopki, które się zmieniły, dostaną znaczek „Różni się od ... w SoloDeck - wklej nową wersję”.

Liczby w stopce PDK (`liczba_dotacje`, `liczba_kluby`, `liczba_rekord`) muszą zgadzać się ze stroną programydlaklubow.pl.

## Nowa marka

```bash
python3 stopki.py nowa <id> "Nazwa firmy"
```

Powstaje `marki/<id>/marka.json` z gotowym wzorem (pełna i krótka). Uzupełnij dane, kolory i adresy obrazków, uruchom `python3 stopki.py`.

Obrazki muszą leżeć pod adresem https na stronie marki (np. `https://marka.pl/stopka/`), zdjęcie w rozmiarze 2x (stopka 96 px = plik 192 px). Po wklejeniu do SoloDeck obrazki są dołączane do maila, w Gmailu są pobierane z tego adresu.

## Układ plików

- `stopki.py` - generator i kontrola (bez bibliotek zewnętrznych).
- `wspolne.json` - dane wspólne dla wszystkich marek.
- `marki/<id>/marka.json` - dane marki: `dane`, `obrazki`, `styl`, `social`, `solodeck` (nazwy stopek w SoloDeck), `warianty_z_wzoru`.
- `marki/<id>/pelna.html`, `krotka.html` - własny wygląd marki. Pola w podwójnych klamrach, np. `{{telefon}}`. Gdy pliku nie ma, a wariant jest na liście `warianty_z_wzoru`, używany jest wzór ogólny.
- `wzory/` - wzór ogólny (pełna, krótka) i wzór `marka.json` dla nowej marki.
- `wynik/` - zbudowane stopki i podgląd (poza gitem, zawsze do odtworzenia).

Zapisy telefonu dostępne w szablonach: `{{telefon}}` (798 690 557), `{{telefon_link}}` (+48798690557), `{{telefon_plus}}` (+48 798 690 557), `{{telefon_nbsp}}` (z twardymi spacjami), `{{telefon_wa}}` (do linku wa.me). To samo dla pola `whatsapp`.
Fragment opcjonalny: `{{#pole}}...{{/pole}}` pokazuje się, gdy pole jest wypełnione; `{{^pole}}...{{/pole}}`, gdy jest puste.

## Stan (26.11.2026)

- W generatorze: PDK (pełna, krótka), Zina (pełna, krótka), Kitzo (pełna), Smart Pixel (pełna) - szablony wzięte ze stopek zapisanych w SoloDeck, wynik jest z nimi identyczny.
- Nowe, jeszcze nie w SoloDeck: Kitzo krótka, Smart Pixel krótka (ze wzoru ogólnego).
- Poza generatorem: stopka „Priv” (prywatny adres, zostaje tylko w SoloDeck).
- Starsze źródła stopek w innych projektach nie są już źródłem prawdy: `PDK NOWA STRONA/stopka-email`, `Kitzo-www/docs/stopka`, `smartpixel-nextjs/public/email/stopka-piotr-bak.html`, `Katalog 26/katalog-zina-www/podpisy`. Obrazków w tych projektach nie kasuj - stopki z nich korzystają.

## Archiwum

`pdk-2026/` oraz pliki `LOGO PROGRAMY DLA KLUBOW.png` i `PITER.png` to starsze wersje stopki PDK. Zostają, bo używają ich wysłane już maile.
