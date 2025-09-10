import time
import argparse
import re
from urllib.parse import quote_plus

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    ElementClickInterceptedException, StaleElementReferenceException
)

import pandas as pd


def build_search_url(transaction: str, city: str, price_min: int, price_max: int, area_min: int, area_max: int, property_type: str = "mieszkanie"):
    tr = "sprzedaz" if transaction.lower() in ("kupno", "sprzedaz", "k") else "wynajem"
    city_slug = quote_plus(city.lower().replace(' ', '-'))

    base = f"https://www.otodom.pl/pl/oferty/{tr}/{property_type}/{city_slug}"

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
    elems = driver.find_elements(By.XPATH, "//a[contains(@href, '/oferta/')]")
    seen = set()
    for a in elems:
        try:
            href = a.get_attribute('href')
            if not href or '/oferta/' not in href:
                continue
            if href in seen:
                continue
            seen.add(href)

            text = a.text.strip()
            # Próba ekstrakcji ceny i powierzchni z tekstu linku (często znajdują się obok siebie)
            price_text = ''
            area_text = ''

            # Jeśli element zawiera specyficzne pola, próbujemy je znaleźć po-raz jeszcze
            try:
                parent = a.find_element(By.XPATH, './ancestor::article[1]')
            except Exception:
                parent = a

            # Możliwe miejsca cen/powierzchni — trzeba obserwować źródło
            # Próbujemy pobrać krótkie info z parent
            snippet = parent.text if parent else a.text
            # Proste regexpy do złapania ceny i m2
            m_price = re.search(r"(\d[\d\s]*\d)\s*zł", snippet)
            if m_price:
                price_text = m_price.group(0)
            m_area = re.search(r"(\d+[\.,]?\d*)\s*m[²2]", snippet)
            if m_area:
                area_text = m_area.group(0)

            title = text.split('\n')[0] if text else ''

            results.append({
                'title': title,
                'link': href,
                'price_text': price_text,
                'area_text': area_text,
            })
        except Exception:
            continue
    return results


def crawl_otodom(transaction: str, city: str, price_min: int, price_max: int, area_min: int, area_max: int, max_pages: int = 3, headless: bool = True):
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
                # upewnij się, że paginacja jest obecna
                wait.until(EC.presence_of_element_located((By.XPATH, "//ul[@data-cy='nexus-pagination-component']")))

                # xpath szukający <li> z numerem strony = next_page (bierze tekst z wszystkich potomków)
                xpath = f"//ul[@data-cy='nexus-pagination-component']//li[normalize-space(.)='{next_page}' and not(@aria-disabled='true')]"

                # czekamy aż element będzie klikalny
                next_li = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.XPATH, xpath)))

                # scroll + klik przez JS (pewniejsze dla niestandardowych elementów)
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_li)
                driver.execute_script("arguments[0].click();", next_li)

                current_page += 1
                time.sleep(1.5)

            except (
            TimeoutException, NoSuchElementException, ElementClickInterceptedException, StaleElementReferenceException):
                # fallback: spróbuj kliknąć przycisk "next" (ma title / aria-label "Go to next Page")
                try:
                    forward_xpath = "//ul[@data-cy='nexus-pagination-component']//li[@title='Go to next Page' or @aria-label='Go to next Page']"
                    forward_li = WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.XPATH, forward_xpath)))
                    driver.execute_script("arguments[0].click();", forward_li)
                    current_page += 1
                    time.sleep(1.5)
                except Exception:
                    # brak następnej strony — kończymy pętlę
                    break

        df = pd.DataFrame(all_listings)
        fname = f"otodom_{city.replace(' ','_')}_{transaction}.csv"
        df.to_csv(fname, index=False, encoding='utf-8-sig')
        print(f'Zapisano {len(df)} rekordów do {fname}')
        return df

    finally:
        driver.quit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Otodom scraper - prosty przykład (Selenium)')
    parser.add_argument('--transaction', default='kupno', help='kupno/wynajem')
    parser.add_argument('--city', required=True, help='Miasto, np. Warszawa')
    parser.add_argument('--price_min', type=int, default=None)
    parser.add_argument('--price_max', type=int, default=None)
    parser.add_argument('--area_min', type=int, default=None)
    parser.add_argument('--area_max', type=int, default=None)
    parser.add_argument('--pages', type=int, default=2, help='Ile stron paginacji przeszukać')
    parser.add_argument('--headless', action='store_true', help='Uruchom w trybie headless')

    args = parser.parse_args()

    df = crawl_otodom(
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


# python main.py --city "Gdansk" --transaction wynajem --price_min 1000 --price_max 3000 --area_min 40 --area_max 100 --pages 3 --headless
