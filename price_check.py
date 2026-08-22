"""
price_check.py — получение цен на товар в Яндекс.Лавке через управляемый браузер (Playwright).

ВАЖНО, честно:
- perekrestok.ru и 5ka.ru отсюда убраны: оба активно блокируют headless-браузер
  (Перекрёсток — капчей "разверните картинку", 5ka.ru — сразу отказом с сообщением
  про "проблемы со связью/VPN"). Официального самостоятельного API для чтения цен
  у X5 Group нет — есть только портал для поставщиков (dialog.x5.ru) и Kuper Orders
  API для приёма заказов магазином, ни то ни другое не отдаёт каталог цен наружу.
- Яндекс.Лавка headless-браузер не блокирует и отдаёт реальную разметку с ценами
  (проверено вручную: все селекторы ниже — это фактические data-testid со страницы
  поиска и модалки выбора адреса, а не догадки).
- Без указанного адреса доставки Лавка показывает "демо-каталог" с нерелевантными
  ценами. Поэтому search_prices() сама проходит диалог выбора адреса (по умолчанию
  соглашается с адресом, который Лавка определила по IP; можно передать свой через
  параметр address) — после этого демо-баннер пропадает и показываются настоящие
  цены и ассортимент для этого адреса.
- Раз сравнивать теперь не с чем (остался один рабочий источник), скрипт не
  сравнивает магазины между собой, а просто возвращает найденные по запросу
  товары с ценами, отсортированные от дешёвых к дорогим.
"""
import asyncio
from dataclasses import dataclass

from playwright.async_api import async_playwright

LAVKA_SEARCH_URL = "https://lavka.yandex.ru/search?text={query}"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class PriceResult:
    item: str
    price: float | None
    old_price: float | None
    url: str
    found: bool


async def search_prices(query: str, address: str | None = None, limit: int = 10) -> list[PriceResult]:
    url = LAVKA_SEARCH_URL.format(query=query)
    results: list[PriceResult] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent=USER_AGENT,
            locale="ru-RU",
            viewport={"width": 1280, "height": 900},
        )
        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        await page.wait_for_timeout(3000)  # каталог и модалки догружаются JS'ом

        await _dismiss_promo_modal(page)
        await _set_address(page, address)
        await page.wait_for_timeout(1500)  # каталог перестраивается под новый адрес

        cards = await page.query_selector_all("[data-testid='product-card']")
        for card in cards[:limit]:
            name_el = await card.query_selector("a[data-type='product-card-link']")
            name = _clean_text(await name_el.inner_text()) if name_el else query

            price_el = await card.query_selector("[data-testid='price-text']")
            old_price_el = await card.query_selector("[data-testid='price-old-text']")

            price = _parse_price(await price_el.inner_text()) if price_el else None
            old_price = _parse_price(await old_price_el.inner_text()) if old_price_el else None

            results.append(PriceResult(
                item=name,
                price=price,
                old_price=old_price,
                url=url,
                found=price is not None,
            ))

        await browser.close()

    return sorted(results, key=lambda r: (r.price is None, r.price))


async def _dismiss_promo_modal(page) -> None:
    """Закрывает всплывающий QR-баннер приложения ("-30% на первый заказ"), если он есть."""
    ok_button = page.get_by_text("Хорошо", exact=True)
    if await ok_button.count() > 0:
        await ok_button.first.click()
        await page.wait_for_timeout(500)


async def _set_address(page, address: str | None) -> None:
    """Проходит диалог выбора адреса, чтобы уйти из демо-каталога к настоящим ценам.

    Без address соглашается с адресом, который Лавка определила по IP.
    """
    address_button = await page.query_selector("[data-testid='header-address-selection-button']")
    if address_button is None:
        return
    await address_button.click()
    await page.wait_for_timeout(1000)

    if address:
        address_input = await page.query_selector("[data-testid='address-input']")
        if address_input:
            await address_input.fill("")
            await address_input.type(address, delay=30)
            await page.wait_for_timeout(1500)
            suggestion = await page.query_selector("[data-testid='suggest-item']")
            if suggestion:
                await suggestion.click()
                await page.wait_for_timeout(500)

    accept_button = await page.query_selector("[data-testid='accept-address-button']")
    if accept_button:
        await accept_button.click()
        await page.wait_for_timeout(2500)


def _clean_text(raw: str) -> str:
    return raw.replace("\xad", "").replace("​", "").replace("\xa0", " ").strip()


def _parse_price(raw: str) -> float | None:
    cleaned = raw.replace("\xa0", "").replace(" ", "").replace("₽", "").replace(",", ".")
    digits = "".join(ch for ch in cleaned if ch.isdigit() or ch == ".")
    try:
        return float(digits)
    except ValueError:
        return None


if __name__ == "__main__":
    # Ручной тест: python price_check.py
    async def _demo():
        results = await search_prices("молоко", address="Москва, Тверская улица, 1")
        for r in results:
            print(r)

    asyncio.run(_demo())
