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

    # 1. Article ID Extraction
    article_id = url.split('/')[-1].split('?')[0]

    # 2. Page Fetch & Encoding Fix
    response = requests.get(url, headers=headers)
    response.encoding = 'utf-8'  # Prevents corrupt Korean characters

    if response.status_code != 200:
        print(f"Failed to fetch page: {response.status_code}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')

    # 3. Extract Raw Metadata
    raw_title = soup.find('meta', property='og:title')['content'] if soup.find(
        'meta', property='og:title') else "Item"
    raw_desc = soup.find('meta', property='og:description')[
        'content'] if soup.find('meta', property='og:description') else ""
    clean_raw_title = raw_title.split('|')[0].strip()

    # 4. Extract Price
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

    # 5. Async Translation (ko -> en)
    async with Translator() as translator:
        title_res = await translator.translate(clean_raw_title, src='ko', dest='en')
        desc_res = await translator.translate(raw_desc, src='ko', dest='en')
        title_en = title_res.text
        desc_en = desc_res.text

    # 6. Folder Setup
    clean_folder_title = re.sub(
        r'[\\/*?:"<>|]', "", title_en).strip().replace(" ", "_")[:30]
    product_path = os.path.join(base_dir, f"{article_id}_{clean_folder_title}")
    os.makedirs(product_path, exist_ok=True)

    # 7. Extract All Carousel Image URLs
    image_urls = []

    # Strategy A: Parse __NEXT_DATA__ JSON state block
    next_data_script = soup.find('script', id='__NEXT_DATA__')

    print(next_data_script)

    if next_data_script and next_data_script.string:
        try:
            page_data = json.loads(next_data_script.string)

            # Save the raw Next.js data for inspection
            with open("next_data.json", "w", encoding="utf-8") as f:
                json.dump(page_data, f, ensure_ascii=False, indent=4)

            print("Saved __NEXT_DATA__ to next_data.json")

            def find_photos(obj):
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if k in ['photos', 'images', 'imageUrls'] and isinstance(v, list):
                            for img in v:
                                if isinstance(img, str) and img.startswith('http'):
                                    image_urls.append(img)
                                elif isinstance(img, dict) and 'url' in img:
                                    image_urls.append(img['url'])
                        else:
                            find_photos(v)
                elif isinstance(obj, list):
                    for item in obj:
                        find_photos(item)

            find_photos(page_data)
        except Exception as e:
            print(f"__NEXT_DATA__ parse warning: {e}")

    # Strategy B: Fallback to DOM Scanning for CDN links
    if not image_urls:
        for img in soup.find_all('img'):
            src = img.get('data-src') or img.get('src') or img.get('srcset')
            if src:
                clean_src = src.split('?')[0] if '?' in src else src
                if ('daangn' in clean_src or 'dn-daangn' in clean_src) and clean_src not in image_urls:
                    image_urls.append(clean_src)

    # Strategy C: Fallback to single og:image
    if not image_urls:
        og_img = soup.find('meta', property='og:image')
        if og_img and og_img.get('content'):
            image_urls.append(og_img['content'])

    # Deduplicate while keeping order
    unique_image_urls = list(dict.fromkeys(image_urls))

    # 8. Download All Found Images
    image_count = 0
    for idx, img_url in enumerate(unique_image_urls, 1):
        try:
            img_res = requests.get(img_url, headers=headers)
            if img_res.status_code == 200:
                img_filename = os.path.join(product_path, f"image_{idx}.jpg")
                with open(img_filename, 'wb') as f:
                    f.write(img_res.content)
                image_count += 1
        except Exception as e:
            print(f"Failed image {idx} download: {e}")

    # 9. Output Metadata File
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

    print(
        f"Successfully catalogued! Downloaded {image_count} image(s) to: {product_path}")

# Driver block
if __name__ == "__main__":
    url = "https://www.daangn.com/articles/1103105235"
    asyncio.run(catalog_daangn_item_to_folder(url))
