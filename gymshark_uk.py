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


def read_page(session, gender, page):
    response = session.get(
        f"{COLLECTION_URL}/{gender}", params={"page": page} if page else None, timeout=30
    )
    response.raise_for_status()
    match = PAGE_DATA.search(response.text)
    if not match:
        raise ValueError("Gymshark UK collection page contains no catalog data")
    data = json.loads(match.group(1))
    query = data["query"]
    if (data["locale"], query["collectionSlug"], query.get("genderSlug")) != (
        "en-GB", "last-chance", [gender]
    ):
        raise ValueError(f"Expected the {gender} UK Last Chance collection")
    return data["props"]["pageProps"]["ssrQuery"]


def as_product(hit, max_price):
    category = hit.get("type")
    if not isinstance(category, str):
        return None
    parts = [part.strip() for part in category.split(">")]
    division = parts[1] if len(parts) > 1 else parts[0]
    if not division or (len(parts) == 1 and division.lower() not in {"apparel", "accessories"}):
        return None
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


def listing_hits(session, gender):
    page = 0
    while True:
        result = read_page(session, gender, page)
        total, count, size = result["nbHits"], result["nbPages"], result["hitsPerPage"]
        hits = result["hits"]
        if result["page"] != page or total < 0 or count < 0 or size <= 0 or (total > 0 and count == 0):
            raise ValueError(f"Invalid Gymshark UK {gender} pagination on page {page}")
        missing_page = not hits and total > 0 and (page == 0 or page + 1 < count)
        if not isinstance(hits, list) or len(hits) > size or missing_page:
            raise ValueError(f"Invalid Gymshark UK {gender} results on page {page}")
        yield from hits
        # Pages are refreshed independently. Follow the latest page count.
        if page + 1 >= count:
            if total > page * size + len(hits):
                print(f"Gymshark UK {gender}: scanned all {count} published pages "
                      f"for {total} reported results")
            return
        page += 1
        time.sleep(0.5)


def fetch_all(max_price=20):
    products = {}
    unclassified = set()
    with requests.Session() as session:
        # The two public listings have separate result limits and can share unisex products.
        for gender in ("mens", "womens"):
            for hit in listing_hits(session, gender):
                product = as_product(hit, max_price)
                if product is None:
                    unclassified.add(hit["id"])
                else:
                    products[product["id"]] = product
    skipped = len(unclassified - products.keys())
    if skipped:
        print(f"Gymshark UK skipped {skipped} products with no usable category")
    return list(products.values())
