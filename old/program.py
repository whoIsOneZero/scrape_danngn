import os
import re
import json
import asyncio
import requests
from bs4 import BeautifulSoup
from googletrans import Translator


async def catalog_daangn_item_to_folder(url: str, base_dir: str = "catalogue_data", krw_to_ghs_rate: float = 0.011):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    article_id = url.split('/')[-1].split('?')[0]

    response = requests.get(url, headers=headers)
    response.encoding = 'utf-8'  # FIX 1: Enforce UTF-8 encoding

    if response.status_code != 200:
        print(f"Failed to fetch page: {response.status_code}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')

    # Extract Raw Korean Text
    raw_title = soup.find('meta', property='og:title')['content'] if soup.find(
        'meta', property='og:title') else "Item"
    raw_desc = soup.find('meta', property='og:description')[
        'content'] if soup.find('meta', property='og:description') else ""

    # Clean Title (Remove "| 당근 중고거래" suffix if present)
    clean_raw_title = raw_title.split('|')[0].strip()

    # FIX 2: Extract Price properly
    price_meta = soup.find('meta', property='product:price:amount') or soup.find(
        'meta', property='og:price:amount')
    if price_meta and price_meta.get('content'):
        numeric_price = int(float(price_meta['content']))
    else:
        price_elem = soup.find(
            'p', id='article-price') or soup.select_one('[class*="price"]')
        price_str = price_elem.text.strip() if price_elem else "0"
        numeric_price = int(re.sub(r'[^\d]', '', price_str)) if re.search(
            r'\d', price_str) else 0

    price_ghs = round(numeric_price * krw_to_ghs_rate, 2)

    # Translate Korean to English
    async with Translator() as translator:
        title_res = await translator.translate(clean_raw_title, src='ko', dest='en')
        desc_res = await translator.translate(raw_desc, src='ko', dest='en')
        title_en = title_res.text
        desc_en = desc_res.text

    # Create Directory
    clean_folder_title = re.sub(
        r'[\\/*?:"<>|]', "", title_en).strip().replace(" ", "_")[:30]
    product_path = os.path.join(base_dir, f"{article_id}_{clean_folder_title}")
    os.makedirs(product_path, exist_ok=True)

    # FIX 3: Extract Images from OG tag + DOM
    image_urls = []
    og_img = soup.find('meta', property='og:image')
    if og_img and og_img.get('content'):
        image_urls.append(og_img['content'])

    # Download imagery
    image_count = 0
    for idx, img_url in enumerate(image_urls, 1):
        try:
            img_data = requests.get(img_url, headers=headers).content
            img_filename = os.path.join(product_path, f"image_{idx}.jpg")
            with open(img_filename, 'wb') as f:
                f.write(img_data)
            image_count += 1
        except Exception as e:
            print(f"Failed image download: {e}")

    # Write Metadata JSON
    catalog_entry = {
        "article_id": article_id,
        "title_kr": clean_raw_title,
        "title_en": title_en,
        "price_krw": numeric_price,
        "price_ghs": price_ghs,
        "description_en": desc_en,
        "images_downloaded": image_count,
        "source_url": url
    }

    with open(os.path.join(product_path, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(catalog_entry, f, ensure_ascii=False, indent=4)

    print(f"Successfully catalogued! Saved to: {product_path}")

if __name__ == "__main__":
    asyncio.run(catalog_daangn_item_to_folder(
        "https://www.daangn.com/articles/1188592035"))
