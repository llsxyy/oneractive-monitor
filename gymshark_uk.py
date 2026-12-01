import json
import math
import re
import time

import requests


SHOP = "https://uk.gymshark.com"
COLLECTION_URL = f"{SHOP}/collections/last-chance"
PAGE_DATA = re.compile(
    r"""<script\b[^>]*\bid=["']__NEXT_DATA__["'][^>]*>(.*?)</script\s*>""",
    re.IGNORECASE | re.DOTALL,
)


def read_page(session, page):
    response = session.get(COLLECTION_URL, params={"page": page} if page else None, timeout=30)
    response.raise_for_status()
    match = PAGE_DATA.search(response.text)
    if not match:
        raise ValueError("Gymshark UK collection page contains no catalog data")
    data = json.loads(match.group(1))
    if data["locale"] != "en-GB" or data["query"]["collectionSlug"] != "last-chance":
        raise ValueError("Expected the UK Last Chance collection")
    return data["props"]["pageProps"]["ssrQuery"]


def as_product(hit, max_price):
    division = hit["type"].split(">")[1].strip()
    genders = hit["gender"]
    tags = [name for key, name in (("f", "Womens"), ("m", "Mens")) if key in genders]
    tags.append(f"division:{division}")
    variants = []
    for variant in hit["availableSizes"]:
        price = variant["price"]
        available = variant["inStock"]
        if not isinstance(available, bool) or not math.isfinite(price) or price < 0:
            raise ValueError(f"Invalid UK variant stock or price for {hit['handle']}")
        if price < max_price:
            variants.append({
                "id": variant["id"],
                "title": variant["size"].upper(),
                "price": price,
                "compare_at_price": hit.get("compareAtPrice"),
                "available": available,
            })
    title = hit["title"]
    if hit.get("colour"):
        title = f"{title} | {hit['colour']}"
    return {
        "id": hit["id"],
        "handle": hit["handle"],
        "title": title,
        "tags": tags,
        "variants": variants,
    }


def fetch_all(max_price=20):
    products = {}
    with requests.Session() as session:
        result = read_page(session, 0)
        total, page_count, page_size = result["nbHits"], result["nbPages"], result["hitsPerPage"]
        if total <= 0 or page_size <= 0 or page_count != math.ceil(total / page_size):
            raise ValueError("Gymshark UK is not offering the complete collection")
        for page in range(page_count):
            if page:
                time.sleep(0.5)
                result = read_page(session, page)
            if (result["page"], result["nbHits"], result["nbPages"], result["hitsPerPage"]) != (
                page, total, page_count, page_size
            ):
                raise ValueError("Gymshark UK pagination changed during the scan")
            hits = result["hits"]
            if len(hits) != min(page_size, total - page * page_size):
                raise ValueError(f"Incomplete Gymshark UK collection page {page}")
            for hit in hits:
                products[hit["id"]] = as_product(hit, max_price)
    if len(products) != total:
        raise ValueError("Gymshark UK collection returned duplicate or missing products")
    return list(products.values())
