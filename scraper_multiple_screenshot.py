
import os
import re
import json
import time
import random
import asyncio
import logging
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from googletrans import Translator
from playwright.async_api import async_playwright

BASE_DIR = "c_data"
LINKS_FILE = "links.txt"
FAILED_FILE = "failed.txt"

KRW_TO_GHS = 0.011
HEADLESS = True
DEBUG = False

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)


def load_links(filename=LINKS_FILE):
    with open(filename, encoding="utf-8") as f:
        return [
            line.strip()
            for line in f
            if line.strip() and not line.startswith("#")
        ]


def article_id_from_url(url):
    return url.split("/")[-1].split("?")[0]


def already_downloaded(article_id):
    os.makedirs(BASE_DIR, exist_ok=True)
    return any(
        name.startswith(article_id + "_")
        for name in os.listdir(BASE_DIR)
    )


def save_failed(url):
    with open(FAILED_FILE, "a", encoding="utf-8") as f:
        f.write(url + "\n")


class DaangnScraper:

    def __init__(self):
        self.browser = None
        self.page = None

    async def start(self):
        self.playwright = await async_playwright().start()

        self.browser = await self.playwright.chromium.launch(
            headless=HEADLESS
        )

        self.page = await self.browser.new_page(
            user_agent=HEADERS["User-Agent"]
        )

    async def close(self):
        if self.page:
            await self.page.close()

        if self.browser:
            await self.browser.close()

        await self.playwright.stop()

    async def scrape(self, url):

        article_id = article_id_from_url(url)

        if already_downloaded(article_id):
            logging.info("%s already exists. Skipping.", article_id)
            return

        await self.page.goto(
            url,
            wait_until="networkidle",
            timeout=60000,
        )

        html = await self.page.content()

        if DEBUG:
            Path("debug").mkdir(exist_ok=True)

            with open(
                f"debug/{article_id}.html",
                "w",
                encoding="utf-8",
            ) as f:
                f.write(html)

            await self.page.screenshot(
                path=f"debug/{article_id}.png",
                full_page=True,
            )

        soup = BeautifulSoup(html, "html.parser")

        raw_title = (
            soup.find("meta", property="og:title")["content"]
            if soup.find("meta", property="og:title")
            else "Item"
        )

        raw_desc = (
            soup.find("meta", property="og:description")["content"]
            if soup.find("meta", property="og:description")
            else ""
        )

        title_kr = raw_title.split("|")[0].strip()

        price_meta = (
            soup.find("meta", property="product:price:amount")
            or soup.find("meta", property="og:price:amount")
        )

        if price_meta:
            price_krw = int(float(price_meta["content"]))
        else:
            price_krw = 0

        async with Translator() as translator:
            title_en = (
                await translator.translate(
                    title_kr,
                    src="ko",
                    dest="en",
                )
            ).text

            desc_en = (
                await translator.translate(
                    raw_desc,
                    src="ko",
                    dest="en",
                )
            ).text

        folder = re.sub(
            r'[\\/*?:"<>|]',
            "",
            title_en
        ).replace(" ", "_")[:30]

        product_dir = os.path.join(
            BASE_DIR,
            f"{article_id}_{folder}",
        )

        os.makedirs(product_dir, exist_ok=True)

        # Save a screenshot of the rendered page
        await self.page.screenshot(
            path=os.path.join(product_dir, "page.png"),
            full_page=True
        )

        image_urls = await self.page.locator("img").evaluate_all(
            """
            imgs => imgs
                .map(img =>
                    img.currentSrc ||
                    img.src ||
                    img.dataset.src ||
                    ""
                )
            """
        )

        image_urls = list(dict.fromkeys(
            i.split("?")[0]
            for i in image_urls
            if i.startswith("http")
        ))

        downloaded = 0

        for i, img in enumerate(image_urls, start=1):
            try:
                r = requests.get(
                    img,
                    headers=HEADERS,
                    timeout=30,
                )

                if r.status_code == 200:
                    with open(
                        os.path.join(
                            product_dir,
                            f"image_{i}.jpg"
                        ),
                        "wb",
                    ) as f:
                        f.write(r.content)

                    downloaded += 1

            except Exception as e:
                logging.warning(e)

        metadata = {
            "article_id": article_id,
            "title_kr": title_kr,
            "title_en": title_en,
            "price_krw": price_krw,
            "price_ghs": round(price_krw * KRW_TO_GHS, 2),
            "description_en": desc_en,
            "images_downloaded": downloaded,
            "source_url": url,
        }

        with open(
            os.path.join(product_dir, "metadata.json"),
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(
                metadata,
                f,
                ensure_ascii=False,
                indent=4,
            )

        logging.info(
            "Done: %s (%d images)",
            article_id,
            downloaded,
        )


async def main():

    urls = load_links()

    scraper = DaangnScraper()

    await scraper.start()

    try:

        total = len(urls)

        for index, url in enumerate(urls, start=1):

            logging.info("[%d/%d] %s", index, total, url)

            success = False

            for attempt in range(3):

                try:

                    await scraper.scrape(url)

                    success = True
                    break

                except Exception as e:

                    wait = (attempt + 1) * 10

                    logging.warning(
                        "Attempt %d failed: %s",
                        attempt + 1,
                        e,
                    )

                    if attempt < 2:
                        logging.info(
                            "Retrying in %d seconds...",
                            wait,
                        )
                        await asyncio.sleep(wait)

            if not success:
                save_failed(url)

            delay = random.uniform(5, 10)

            logging.info(
                "Sleeping %.1f seconds...",
                delay,
            )

            await asyncio.sleep(delay)

    finally:

        await scraper.close()


if __name__ == "__main__":
    asyncio.run(main())
