import os
import re
import json
import asyncio
import requests

from bs4 import BeautifulSoup
from googletrans import Translator
from playwright.async_api import async_playwright


async def catalog_daangn_item_to_folder(
    url: str,
    base_dir: str = "catalogue_data",
    krw_to_ghs_rate: float = 0.011,
):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    article_id = url.split("/")[-1].split("?")[0]

    ############################################################
    # Load page using Playwright
    ############################################################

    async with async_playwright() as p:

        browser = await p.chromium.launch(
            headless=True
        )

        page = await browser.new_page(
            user_agent=headers["User-Agent"]
        )

        await page.goto(url, wait_until="networkidle")

        # Save screenshot for debugging
        await page.screenshot(
            path="debug.png",
            full_page=True
        )

        html = await page.content()

        with open("rendered.html", "w", encoding="utf-8") as f:
            f.write(html)

        soup = BeautifulSoup(html, "html.parser")

        ############################################################
        # Metadata
        ############################################################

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

        clean_raw_title = raw_title.split("|")[0].strip()

        ############################################################
        # Price
        ############################################################

        price_meta = (
            soup.find("meta", property="product:price:amount")
            or soup.find("meta", property="og:price:amount")
        )

        if price_meta and price_meta.get("content"):
            numeric_price = int(float(price_meta["content"]))
        else:
            price_elem = (
                soup.find("p", id="article-price")
                or soup.select_one('[class*="price"]')
            )

            price_str = price_elem.text.strip() if price_elem else "0"

            numeric_price = (
                int(re.sub(r"[^\d]", "", price_str))
                if re.search(r"\d", price_str)
                else 0
            )

        ############################################################
        # Translation
        ############################################################

        async with Translator() as translator:

            title_res = await translator.translate(
                clean_raw_title,
                src="ko",
                dest="en",
            )

            desc_res = await translator.translate(
                raw_desc,
                src="ko",
                dest="en",
            )

        title_en = title_res.text
        desc_en = desc_res.text

        ############################################################
        # Folder
        ############################################################

        clean_folder_title = (
            re.sub(r'[\\/*?:"<>|]', "", title_en)
            .strip()
            .replace(" ", "_")[:30]
        )

        product_path = os.path.join(
            base_dir,
            f"{article_id}_{clean_folder_title}",
        )

        os.makedirs(product_path, exist_ok=True)

        ############################################################
        # Extract all image URLs from rendered DOM
        ############################################################

        image_urls = await page.locator("img").evaluate_all(
            """
            imgs => imgs.map(img =>
                img.currentSrc ||
                img.src ||
                img.dataset.src ||
                ""
            )
            """
        )

        image_urls = [
            i.split("?")[0]
            for i in image_urls
            if i.startswith("http")
        ]

        image_urls = list(dict.fromkeys(image_urls))

        print("\n========== Images Found ==========")

        for img in image_urls:
            print(img)

        print("==================================\n")

        ############################################################
        # Download images
        ############################################################

        image_count = 0

        for idx, img_url in enumerate(image_urls, start=1):

            try:

                img_res = requests.get(
                    img_url,
                    headers=headers,
                    timeout=20,
                )

                if img_res.status_code == 200:

                    filename = os.path.join(
                        product_path,
                        f"image_{idx}.jpg",
                    )

                    with open(filename, "wb") as f:
                        f.write(img_res.content)

                    image_count += 1

            except Exception as e:
                print(e)

        ############################################################
        # Metadata
        ############################################################

        metadata = {
            "article_id": article_id,
            "title_kr": clean_raw_title,
            "title_en": title_en,
            "price_krw": numeric_price,
            "price_ghs": round(
                numeric_price * krw_to_ghs_rate,
                2,
            ),
            "description_en": desc_en,
            "images_downloaded": image_count,
            "source_url": url,
        }

        with open(
            os.path.join(product_path, "metadata.json"),
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(
                metadata,
                f,
                ensure_ascii=False,
                indent=4,
            )

        await browser.close()

    print(
        f"\nFinished! Downloaded {image_count} image(s).\nSaved to: {product_path}"
    )


if __name__ == "__main__":

    url = "https://www.daangn.com/articles/1103105235"

    asyncio.run(
        catalog_daangn_item_to_folder(url)
    )
