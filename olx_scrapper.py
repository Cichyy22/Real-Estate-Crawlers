import time
import argparse
from urllib.parse import quote_plus

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

import pandas as pd


def build_search_url(transaction: str, city: str, price_min: int, price_max: int, area_min: int, area_max: int, property_type: str = "mieszkania"):
    tr = "sprzedaz" if transaction.lower() in ("kupno", "sprzedaz", "k") else "wynajem"
    city_slug = quote_plus(city.lower().replace(' ', '-'))

    base = f"https://www.olx.pl/nieruchomosci/{property_type}/{tr}/{city_slug}"

    params = []
    if price_min is not None:
        params.append(f"search[filter_float_price:from]={int(price_min)}")
    if price_max is not None:
        params.append(f"search[filter_float_price:to]={int(price_max)}")
    if area_min is not None:
        params.append(f"search[filter_float_m:from]={int(area_min)}")
    if area_max is not None:
        params.append(f"search[filter_float_m:to]={int(area_max)}")

    if params:
        return base + "?" + "&".join(params)
    else:
        return base


def start_driver(headless: bool = True):
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36')

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(30)
    return driver


def accept_cookies_if_present(driver, wait: WebDriverWait):
    selectors = [
        "//button[contains(., 'Akceptuję') or contains(., 'Akceptuj') or contains(., 'Zgadzam się') ]",
        "//button[contains(@data-cy, 'cookies-banner-accept')]",
        "//button[contains(., 'Przejdź dalej')]",
    ]
    for sel in selectors:
        try:
            btn = wait.until(EC.element_to_be_clickable((By.XPATH, sel)))
            btn.click()
            time.sleep(1)
            return
        except Exception:
            continue


def parse_listings_from_page(driver) -> list:
    results = []
    seen = set()

    cards = driver.find_elements(By.XPATH, "//div[@class='css-1r93q13']")

    for card in cards:
        try:
            link_elem = card.find_element(By.XPATH, ".//a[contains(@href, '/d/oferta/')]")
            href = link_elem.get_attribute("href")
            if not href or href in seen:
                continue
            seen.add(href)

            try:
                title_elem = card.find_element(By.XPATH, ".//h4")
                title = title_elem.text.strip()
            except Exception:
                title = ""

            try:
                price_elem = card.find_element(By.XPATH, ".//p[@data-testid='ad-price']")
                price_text = price_elem.text.strip()
            except Exception:
                price_text = ""

            area_text = ""
            try:
                area_elem = card.find_element(By.XPATH, ".//div[contains(@class,'css-1kfqt7f')]//span")
                if "m²" in area_elem.text or "m2" in area_elem.text:
                    area_text = area_elem.text.strip()
            except Exception:
                pass

            results.append({
                "title": title,
                "link": href,
                "price_text": price_text,
                "area_text": area_text,
            })

        except Exception:
            continue

    return results



def crawl_olx(transaction: str, city: str, price_min: int, price_max: int, area_min: int, area_max: int, max_pages: int = 3, headless: bool = True):
    driver = start_driver(headless=headless)
    wait = WebDriverWait(driver, 10)

    try:
        url = build_search_url(transaction, city, price_min, price_max, area_min, area_max)
        print('Otwieram:', url)
        driver.get(url)
        time.sleep(2)
        accept_cookies_if_present(driver, wait)

        all_listings = []
        current_page = 1
        while current_page <= max_pages:
            print('Parsowanie strony', current_page)
            time.sleep(1)
            listings = parse_listings_from_page(driver)
            print(f'Znaleziono {len(listings)} ofert na stronie {current_page}')
            for l in listings:
                all_listings.append(l)

            try:
                next_page = current_page + 1
                next_btn = driver.find_element(By.XPATH, f"//a[contains(@href, '?page={next_page}')]")
                if 'disabled' in next_btn.get_attribute('class'):
                    break
                next_btn.click()
                current_page += 1
                time.sleep(2)
            except Exception:
                break

        df = pd.DataFrame(all_listings)
        fname = f"olx_{city.replace(' ','_')}_{transaction}.csv"
        df.to_csv(fname, index=False, encoding='utf-8-sig')
        print(f'Zapisano {len(df)} rekordów do {fname}')
        return df

    finally:
        driver.quit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Olx scraper - prosty przykład (Selenium)')
    parser.add_argument('--transaction', default='kupno', help='kupno/wynajem')
    parser.add_argument('--city', required=True, help='Miasto, np. Warszawa')
    parser.add_argument('--price_min', type=int, default=None)
    parser.add_argument('--price_max', type=int, default=None)
    parser.add_argument('--area_min', type=int, default=None)
    parser.add_argument('--area_max', type=int, default=None)
    parser.add_argument('--pages', type=int, default=2, help='Ile stron paginacji przeszukać')
    parser.add_argument('--headless', action='store_true', help='Uruchom w trybie headless')

    args = parser.parse_args()

    df = crawl_olx(
        transaction=args.transaction,
        city=args.city,
        price_min=args.price_min,
        price_max=args.price_max,
        area_min=args.area_min,
        area_max=args.area_max,
        max_pages=args.pages,
        headless=args.headless,
    )

    print('\nGotowe!')

 # python olx_scrapper.py --city "Gdansk" --transaction wynajem --price_min 1000 --price_max 3000 --area_min 40 --area_max 100 --pages 3 --headless
