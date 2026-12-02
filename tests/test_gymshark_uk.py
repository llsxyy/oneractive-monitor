import unittest
from unittest.mock import patch

import requests

import gymshark_uk


def product(product_id, category="Unisex>Apparel>Tops"):
    return {
        "id": product_id,
        "handle": f"shirt-{product_id}",
        "title": "Training Shirt",
        "type": category,
        "gender": ["m", "f"],
        "availableSizes": [
            {"id": product_id * 10, "size": "m", "price": 19.99, "inStock": True},
            {"id": product_id * 10 + 1, "size": "l", "price": 20, "inStock": True},
        ],
    }


def page(number, total, page_count, hits):
    return {
        "page": number,
        "nbHits": total,
        "nbPages": page_count,
        "hitsPerPage": 2,
        "hits": hits,
    }


class GymsharkUKTests(unittest.TestCase):
    def scan(self, pages):
        def read_page(session, gender, number):
            response = pages.pop((gender, number))
            if isinstance(response, Exception):
                raise response
            return response

        with patch.object(gymshark_uk, "read_page", read_page), patch("time.sleep"):
            return gymshark_uk.fetch_all(max_price=20)

    def test_changing_pages_and_shared_products(self):
        shared = product(2)
        pages = {
            ("mens", 0): page(0, 3, 2, [product(1), shared]),
            ("mens", 1): page(1, 5, 3, [shared, product(3)]),
            ("mens", 2): page(2, 5, 3, [product(4)]),
            ("womens", 0): page(0, 4, 2, [product(5), shared]),
            ("womens", 1): page(1, 3, 2, [product(6, category="Unclassified")]),
        }
        products = self.scan(pages)
        self.assertFalse(pages, "Every advertised page should have been visited")
        self.assertCountEqual([row["id"] for row in products], [1, 2, 3, 4, 5])
        for row in products:
            self.assertEqual([v["price"] for v in row["variants"]], [19.99])

    def test_repeated_page_number_is_an_error(self):
        rows = [product(1), product(2)]
        pages = {
            (gender, number): page(0, 4, 2, rows)
            for gender in ("mens", "womens")
            for number in (0, 1)
        }
        with self.assertRaises(ValueError):
            self.scan(pages)

    def test_capped_listing_and_newly_empty_tail_keep_observed_products(self):
        pages = {
            ("mens", 0): page(0, 5, 1, [product(1), product(2)]),
            ("womens", 0): page(0, 3, 2, [product(3), product(4)]),
            ("womens", 1): page(1, 3, 2, []),
        }
        self.assertCountEqual([row["id"] for row in self.scan(pages)], [1, 2, 3, 4])

    def test_failed_page_is_an_error(self):
        pages = {(gender, 0): requests.HTTPError("403") for gender in ("mens", "womens")}
        with self.assertRaises(requests.HTTPError):
            self.scan(pages)
