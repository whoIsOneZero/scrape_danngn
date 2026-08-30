import os
import re
from urllib.parse import urlparse
import requests

url = "https://fem.encar.com/cars/detail/41970902?listAdvType=share&adnm=mo_detail_url"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

response = requests.get(url, headers=headers)

# Extract image URLs using Regex
img_urls = re.findall(
    r'https?://[^\s"]+?\.(?:jpg|png|jpeg|webp)', response.text, re.IGNORECASE
)

# Filter unique Encar vehicle photos
car_photos = list(set([u for u in img_urls if "encar" in u.lower()]))

os.makedirs("car_images", exist_ok=True)

for i, img_url in enumerate(car_photos):
    # Extract extension directly from URL path (ignoring query parameters)
    parsed_path = urlparse(img_url).path
    ext = os.path.splitext(parsed_path)[1].lstrip(".").lower()

    # Fallback to jpg if extension parsing fails
    if not ext:
        ext = "jpg"

    img_res = requests.get(img_url, headers=headers)

    if img_res.status_code == 200:
        # Save raw binary stream to preserve exact quality
        file_path = os.path.join("car_images", f"image_{i+1}.{ext}")
        with open(file_path, "wb") as f:
            f.write(img_res.content)

print(f"Downloaded {len(car_photos)} images with native file extensions.")
