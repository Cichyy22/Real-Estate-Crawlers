# Real-Estate-Crawlers
Crawlers for OLX &amp; Otodom real estate offers with filters (transaction, price, area, city): Python + Selenium, CSV export.

Proste crawlery w Pythonie do pobierania ofert nieruchomości z OLX i Otodom.  
Wyniki zapisywane są do pliku CSV. Projekt wykorzystuje **Selenium**.

Instalacja:
```
pip install selenium webdriver-manager pandas
```

```
python main.py --city "Gdansk" --transaction wynajem --price_min 1000 --price_max 3000 --area_min 40 --area_max 100 --pages 3 --headless
```

```
python olx_scrapper.py --city "Gdansk" --transaction wynajem --price_min 1000 --price_max 3000 --area_min 40 --area_max 100 --pages 3 --headless
```
