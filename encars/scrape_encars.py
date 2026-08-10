import requests
from bs4 import BeautifulSoup
import re
import os

url = "https://fem.encar.com/cars/detail/42474731?listAdvType=share"

# Pretend to be a regular browser
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

response = requests.get(url, headers=headers)

# Extract image URLs using Regex (Encar image CDN URLs usually contain ci.encar.com or encarimg)
img_urls = re.findall(r'https?://[^\s"]+?\.(?:jpg|png|jpeg)', response.text)

# Filter unique Encar vehicle photos
car_photos = list(set([url for url in img_urls if "encar" in url]))

# Download images
os.makedirs("car_images", exist_ok=True)
for i, img_url in enumerate(car_photos):
    img_data = requests.get(img_url).content
    with open(f"car_images/image_{i+1}.jpg", "wb") as f:
        f.write(img_data)

print(f"Downloaded {len(car_photos)} images.")
