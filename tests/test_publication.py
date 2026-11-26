"""Check the public pages and every physical submission from a clean checkout."""

import csv
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import statistics
import unittest
from urllib.parse import unquote, urlparse

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "https://github.com/chatgptopenaiagi/NVIDIA-MOE-OPTIMIZATION-LAB"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attributes):
        attr = dict(attributes)
        if "id" in attr:
            self.ids.add(attr["id"])
        for key in ("href", "src"):
            if key in attr:
                self.links.append(attr[key])


class PublicationTests(unittest.TestCase):
    def test_site_navigation(self):
        for page in (ROOT / "docs").glob("*.html"):
            doc = Links()
            doc.feed(page.read_text(encoding="utf8"))
            for link in doc.links:
                parsed = urlparse(link)
                if link.startswith((PROJECT + "/blob/main/", PROJECT + "/tree/main/")):
                    target = ROOT / unquote(link.split("/main/", 1)[1])
                    self.assertTrue(target.exists(), link)
                elif not parsed.scheme:
                    target = page.parent / unquote(parsed.path) if parsed.path else page
                    self.assertTrue(target.is_file(), link)
                    if target == page and parsed.fragment:
                        self.assertIn(parsed.fragment, doc.ids)
            self.assertFalse(
                any(
                    urlparse(url).scheme
                    for url in re.findall(
                        r'<script[^>]+src="([^"]+)"', page.read_text(encoding="utf8")
                    )
                )
            )

    def test_registry_records(self):
        schema = json.loads(
            (ROOT / "schemas/results.schema.json").read_text(encoding="utf8")
        )
        for folder in (ROOT / "reference-platforms").glob("platform-*/"):
            data = json.loads((folder / "results.json").read_text(encoding="utf8"))
            jsonschema.Draft202012Validator(schema).validate(data)
            self.assertEqual(data["provenance"], "physical")
            self.assertEqual(data["platform"], folder.name)
            ids = [row["id"] for row in data["trials"]]
            self.assertEqual(len(ids), len(set(ids)))
            with (folder / "results.csv").open(encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(rows)
            self.assertTrue(all(row["trial_id"] in ids for row in rows))
            for group in data["groups"]:
                observations = [
                    r
                    for r in rows
                    if r["trial_id"] == group["trial_id"]
                    and int(r["prompt"]) == group["prompt"]
                    and int(r["generation"]) == group["generation"]
                ]
                self.assertEqual(group["repeats"], len(observations))
                for metric in ("tg", "pp"):
                    actual = statistics.median(float(r[metric]) for r in observations)
                    self.assertAlmostEqual(group[metric], actual, delta=0.00051)
