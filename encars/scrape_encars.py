import os
import re
from html import unescape
import requests

url = "https://fem.encar.com/cars/detail/41970902?listAdvType=share&adnm=mo_detail_url"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://fem.encar.com/",
}

response = requests.get(url, headers=headers)
response.raise_for_status()

html = unescape(response.text)

# Find the original Encar image paths
image_paths = re.findall(
    r'https://ci\.encar\.com/carpicture/[^"\']+?\.(?:jpg|jpeg|png|webp)',
    html,
    re.IGNORECASE
)

# Remove duplicates
image_paths = list(dict.fromkeys(image_paths))

os.makedirs("car_images", exist_ok=True)

for i, base_url in enumerate(image_paths, start=1):

    # Ask Encar's image server for the processed image
    clean_url = (
        base_url
        + "?impolicy=heightRate"
        + "&rh=768"
        + "&cw=1280"
        + "&ch=768"
        + "&cg=Center"
        + "&wtmk=https://ci.encar.com/wt_mark/w_mark_04.png"
    )

    print(f"Downloading {i}:")
    print(clean_url)

    img_res = requests.get(
        clean_url,
        headers=headers,
        timeout=30
    )

    if img_res.status_code != 200:
        print(f"  Failed: {img_res.status_code}")
        continue

    file_path = f"car_images/image_{i}.jpg"

    with open(file_path, "wb") as f:
        f.write(img_res.content)

    print(f"  Saved: {file_path} ({len(img_res.content):,} bytes)")
