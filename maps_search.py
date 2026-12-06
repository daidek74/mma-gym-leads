"""Search Google Maps and read the public listing for each gym."""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

from selenium import webdriver
from store import name_key, phone_key
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

CARD_NAME_SELECTORS = (".qBF1Pd", ".fontHeadlineSmall", "div.NrDZNb")
_READY_DRIVERS: set[str] = set()


class LimitReached(Exception):
    pass


def _chromedriver_path() -> str:
    installed = Path(ChromeDriverManager().install())
    if installed.is_dir() or installed.name != "chromedriver":
        matches = [path for path in installed.rglob("chromedriver") if path.is_file()]
        if not matches and installed.parent.name.startswith("chromedriver"):
            matches = [path for path in installed.parent.rglob("chromedriver") if path.is_file()]
        if not matches:
            raise WebDriverException(f"chromedriver binary not found at {installed}")
        installed = matches[0]
    path = str(installed)
    if path in _READY_DRIVERS:
        return path
    if sys.platform == "darwin":
        subprocess.run(["xattr", "-c", path], check=False, capture_output=True)
        subprocess.run(["codesign", "--force", "--sign", "-", path], check=False, capture_output=True)
    probe = subprocess.run([path, "--version"], capture_output=True, text=True)
    if probe.returncode != 0:
        detail = (probe.stderr or probe.stdout or "").strip()
        raise WebDriverException(f"chromedriver exited {probe.returncode}: {detail}")
    _READY_DRIVERS.add(path)
    return path


def _chrome(headless: bool) -> webdriver.Chrome:
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--log-level=3")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--mute-audio")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
    options.add_experimental_option("useAutomationExtension", False)
    driver = webdriver.Chrome(service=Service(_chromedriver_path()), options=options)
    driver.set_window_size(1920, 1080)
    return driver


def _accept_cookies(driver) -> None:
    selectors = [
        (By.ID, "L2AGLb"),
        (By.CSS_SELECTOR, "button[aria-label='Accept all']"),
        (By.XPATH, "//button[contains(., 'Accept all')]"),
        (By.XPATH, "//button[contains(., 'Accept')]"),
        (By.XPATH, "//button[contains(., 'I agree')]"),
    ]
    for by, selector in selectors:
        try:
            button = WebDriverWait(driver, 3).until(EC.element_to_be_clickable((by, selector)))
            button.click()
            time.sleep(1)
            return
        except Exception:
            continue


def _first_text(driver, selectors: list[str]) -> str:
    for selector in selectors:
        try:
            text = driver.find_element(By.CSS_SELECTOR, selector).text.strip()
            if text:
                return text
        except Exception:
            continue
    return ""


def _first_href(driver, selectors: list[str]) -> str:
    for selector in selectors:
        try:
            href = driver.find_element(By.CSS_SELECTOR, selector).get_attribute("href") or ""
            if href:
                return href.strip()
        except Exception:
            continue
    return ""


def _clean_text(value: str) -> str:
    text = re.sub(r"[\ue000-\uf8ff]", "", value or "")
    return re.sub(r"\s+", " ", text).strip()


def _clean_phone(value: str) -> str:
    text = _clean_text(value)
    digits = re.sub(r"\D", "", text)
    if len(digits) < 10 or len(digits) > 15:
        return ""
    return text


def _clean_website(value: str) -> str:
    url = (value or "").strip()
    if not url or "google.com/maps" in url.lower():
        return ""
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def _social(url: str, host: str) -> str:
    href = (url or "").strip()
    lower = href.lower()
    if host not in lower:
        return ""
    if any(skip in lower for skip in ("/login", "/share", "sharer", "/help", "/privacy")):
        return ""
    if lower.rstrip("/").endswith(host.rstrip("/")):
        return ""
    return href.split("?")[0]


def _rating_and_reviews(driver) -> tuple[str, str]:
    rating = ""
    reviews = ""
    try:
        text = driver.find_element(By.CSS_SELECTOR, "div.F7nice").text.replace("\n", " ")
        rating_match = re.search(r"(\d\.\d)", text)
        review_match = re.search(r"\(([\d,]+)\)", text)
        if rating_match:
            rating = rating_match.group(1)
        if review_match:
            reviews = review_match.group(1).replace(",", "")
    except Exception:
        pass
    return rating, reviews


def _maps_url(driver) -> str:
    try:
        url = driver.current_url or ""
        if "/maps/place/" in url or "cid=" in url:
            return url.split("&")[0]
    except Exception:
        pass
    return ""


def _extract_listing(driver) -> dict | None:
    name = _clean_text(_first_text(driver, ["h1.DUwDvf", ".DUwDvf"]))
    if not name:
        return None

    website = _clean_website(_first_href(driver, ["a[data-item-id='authority']"]))
    phone = _clean_phone(_first_text(driver, ["button[data-item-id^='phone']", "button[data-item-id*='phone']"]))
    address = _clean_text(_first_text(driver, ["button[data-item-id='address']", "button[data-item-id^='address']"]))
    facebook = _social(website, "facebook.com/")
    instagram = _social(website, "instagram.com/")
    email = ""

    try:
        for element in driver.find_elements(By.CSS_SELECTOR, "div.Io6YTe.fontBodyMedium.kR99db"):
            text = element.text.strip()
            if not text:
                continue
            if not phone and _clean_phone(text):
                phone = _clean_phone(text)
            elif not email and "@" in text and "." in text.split("@")[-1] and " " not in text:
                email = _clean_text(text).lower()
            elif not address and re.search(r"\d", text) and "@" not in text and "," in text:
                address = _clean_text(text)
            elif not website:
                try:
                    href = element.find_element(By.TAG_NAME, "a").get_attribute("href") or ""
                    cleaned = _clean_website(href)
                    if cleaned and "facebook.com" not in cleaned and "instagram.com" not in cleaned:
                        website = cleaned
                except Exception:
                    pass
    except Exception:
        pass

    rating, reviews = _rating_and_reviews(driver)
    return {
        "name": name,
        "address": address,
        "phone": phone,
        "website": "" if facebook or instagram else website,
        "email": email,
        "facebook": facebook,
        "instagram": instagram,
        "rating": rating,
        "reviews": reviews,
        "maps_url": _maps_url(driver),
    }


def _end_of_list(driver) -> bool:
    page = driver.page_source
    return any(
        marker in page
        for marker in (
            "You've reached the end of the list",
            "You have reached the end of the list",
        )
    )


def _card_name(card) -> str:
    for selector in CARD_NAME_SELECTORS:
        try:
            text = card.find_element(By.CSS_SELECTOR, selector).text.strip()
            if text:
                return text.split("\n")[0].strip()
        except Exception:
            continue
    try:
        label = card.find_element(By.CSS_SELECTOR, "a.hfpxzc").get_attribute("aria-label") or ""
        return label.split("·")[0].strip()
    except Exception:
        return ""


def _card_phone(card) -> str:
    for match in re.finditer(r"(?:\+\d[\d\s().-]{8,}\d)", card.text or ""):
        digits = re.sub(r"\D", "", match.group(0))
        if 10 <= len(digits) <= 15:
            return digits
    return ""


def _scroll_results(driver, max_attempts: int = 40) -> int:
    feed = driver.find_element(By.CSS_SELECTOR, 'div[role="feed"]')
    last_count = 0
    stable = 0
    for _ in range(max_attempts):
        cards = driver.find_elements(By.CLASS_NAME, "Nv2PK")
        if cards:
            driver.execute_script("arguments[0].scrollIntoView({block: 'end'});", cards[-1])
        driver.execute_script(
            "arguments[0].scrollTop = arguments[0].scrollHeight; arguments[0].scrollBy(0, 600);",
            feed,
        )
        time.sleep(1.1)
        if _end_of_list(driver):
            break
        count = len(driver.find_elements(By.CLASS_NAME, "Nv2PK"))
        if count <= last_count:
            stable += 1
            if stable >= 4:
                break
        else:
            stable = 0
        last_count = count
    return len(driver.find_elements(By.CLASS_NAME, "Nv2PK"))


def _start_chrome(headless: bool) -> webdriver.Chrome:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            return _chrome(headless=headless)
        except WebDriverException as error:
            last_error = error
            time.sleep(2 + attempt)
    raise last_error or WebDriverException(
        "Chrome failed to start. Install Google Chrome, then run this again."
    )


def scrape_maps(
    city: str,
    category: str,
    *,
    headless: bool = True,
    limit: int = 0,
    known_names: set[str] | None = None,
    known_phones: set[str] | None = None,
    on_listing=None,
) -> bool:
    """Open one Maps search. Returns False when --limit stops it early."""
    results: list[dict] = []
    finished = True
    seen: set[tuple[str, str]] = set()
    names = set(known_names or [])
    phones = set(known_phones or [])
    driver = _start_chrome(headless)
    query = f"{category} in {city}"

    def keep(listing: dict) -> None:
        listing["city"] = city
        listing["category"] = category
        results.append(listing)
        names.add(name_key(listing.get("name") or ""))
        digits = phone_key(listing.get("phone") or "")
        if digits:
            phones.add(digits)
        print(f"    + {listing['name']}")
        if on_listing:
            on_listing(listing)
        if limit and len(results) >= limit:
            raise LimitReached()

    try:
        print(f"Searching: {query}")
        driver.get(f"https://www.google.com/maps/search/{quote_plus(query)}")
        time.sleep(2)
        _accept_cookies(driver)
        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'div[role="feed"], h1.DUwDvf'))
            )
        except TimeoutException:
            print(f"  No results for {query}")
            return results

        if not driver.find_elements(By.CSS_SELECTOR, 'div[role="feed"]'):
            listing = _extract_listing(driver)
            if listing and name_key(listing.get("name") or "") not in names:
                keep(listing)
            return finished

        loaded = _scroll_results(driver)
        print(f"  {loaded} listings on the page")
        index = 0
        skipped = 0
        empty_reloads = 0
        while True:
            cards = driver.find_elements(By.CLASS_NAME, "Nv2PK")
            if index >= len(cards):
                if empty_reloads >= 3 or _end_of_list(driver):
                    break
                extra = _scroll_results(driver, max_attempts=8)
                empty_reloads += 1
                if extra <= index:
                    break
                continue
            empty_reloads = 0
            try:
                card_name = name_key(_card_name(cards[index]))
                card_phone = phone_key(_card_phone(cards[index]))
                if (card_name and card_name in names) or (card_phone and card_phone in phones):
                    skipped += 1
                    index += 1
                    continue
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", cards[index])
                time.sleep(0.2)
                cards[index].click()
                WebDriverWait(driver, 6).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "h1.DUwDvf, .DUwDvf"))
                )
                time.sleep(0.4)
                listing = _extract_listing(driver)
                if not listing or not listing.get("name"):
                    skipped += 1
                    index += 1
                    continue
                digits = phone_key(listing.get("phone") or "")
                key = (digits, name_key(listing["name"]))
                if key in seen or key[1] in names or (digits and digits in phones):
                    skipped += 1
                    index += 1
                    continue
                seen.add(key)
                keep(listing)
            except LimitReached:
                raise
            except Exception:
                skipped += 1
            index += 1
        print(f"  Kept {len(results)} new gyms ({skipped} skipped)")
    except LimitReached:
        finished = False
        print(f"  Stopped at {limit} new gyms for this search.")
    finally:
        driver.quit()
    return finished
