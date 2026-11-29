from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "demonstrations/fissures.html"

VALIDATED_FIGURE_IDS = (
    "building-geometry",
    "retaining-wall-source-values",
    "weather-explorer",
    "weather-quality",
    "crack-history",
    "crack-recent",
    "expansion-joint",
    "retaining-wall-processed",
    "retaining-wall-median-day",
    "retaining-wall-extrema-hours",
    "weather-temperature",
    "weather-temperature-range",
    "weather-humidity",
    "weather-light",
    "weather-rainfall",
    "weather-wind-speed",
    "weather-wind-direction",
    "weather-pairplots",
    "tested-factors",
    "recent-crack-forecasts",
    "pruning-follow-up",
)

VALIDATED_THUMBNAIL_SHA256 = {
    "retaining-wall-processed": "a552bbbdce476a64a5935ce315935555b93f2832bcc3a4bf574d547a6e9e6415",
    "building-geometry": "01f364967c3ad258dfa6b21daf32d369dfdaef00c0cc8714d5fc14f1612b5abe",
    "crack-history": "5d235eec95df9e7cda1b49b20c28d44b87e82d5044b0654203cc3af39d687201",
    "crack-recent": "5ab9422a0a736e73d80c50108a4da0d260a9591b2bc28ad7615d14f6172c70eb",
    "expansion-joint": "a59b2cfb868456f8c3cacbcf0186ba50f162ca3aae3615609806cd133ec3c67a",
    "retaining-wall-source-values": "45b728c5902cb6cfb1377e326f99d562b2715a09d6c32418e2cc554507e48428",
    "retaining-wall-extrema-hours": "9bc79b8cecb51e97b39dec6af6c328a09821d1ccf1096553b664464ca79f32de",
    "retaining-wall-median-day": "5926e081b393da2e25f1a88b16e6c482efbbd8d4d14a0f4570b36d88822b10b2",
    "weather-explorer": "083a69d1c7c9a8f8203c62563f2ce645ea42593f4ff43b188d7c7fe84df696a6",
    "weather-humidity": "632256afb77d8952871ef91b846f3d1624a2233de1e0fb5a87e946de970e2f28",
    "weather-light": "048b27233ccc388bb763703be2f98f8a20275ab411bebe6eb706521eee9b35d9",
    "weather-pairplots": "ee79a5093b495b5bfdc40c925cbd611c9c308834f8d34e9f538b30f703bb680e",
    "weather-quality": "43b2467c72f9a3a1a84c8cae92794ac34cf5a4488bdb063fca4a0bd54f6e1497",
    "weather-rainfall": "5022be9804acde1f1f7afe8c8a6c46d83cb87a6a9518e6240c673e34fbf4f67b",
    "weather-temperature": "eb323caf15b80056707943806706b34fc365a279f93787766f4daa10740b6d2e",
    "weather-temperature-range": "6c344f8a400c0226b2bbde52b9920e6716742e9839c18b0a87fa7abe25154e07",
    "weather-wind-direction": "50db0f7ab68e88937813500f5ad2e94c4c36e3961bdede1b6647d4c1c7b6b13b",
    "weather-wind-speed": "8a8e037ea10412e2c38d9b818506f5ab9dae2190642cf46fe8ce775eb0689a16",
}


class FigureIdParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.identifiers: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        identifier = attributes.get("data-figure-id")
        if tag == "img" and identifier:
            self.identifiers.append(identifier)


class VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in {"script", "style"}:
            self.hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.hidden_depth == 0:
            self.parts.append(data)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self.parts).split())


class Demo2FourPhasePresentationTests(unittest.TestCase):
    def test_public_catalogue_follows_the_three_requested_steps(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        parser = FigureIdParser()
        parser.feed(page)
        parser.close()

        self.assertEqual(tuple(parser.identifiers), VALIDATED_FIGURE_IDS)
        self.assertIn('id="etape-1"', page)
        self.assertIn('id="etape-2"', page)
        self.assertIn('id="etape-3"', page)
        self.assertIn("Étape 1 · Présentation, acquisition et qualité", page)
        self.assertIn("Étape 2 · Traitement et dataviz", page)
        self.assertIn("Étape 3 · Analyses et prévisions", page)
        self.assertIn('<a href="#etape-3">Étape 3 · Analyses et prévisions <span>3</span></a>', page)
        self.assertNotIn("Famille 01", page)
        self.assertNotIn("Famille 02", page)
        self.assertNotIn("Famille 03", page)
        self.assertNotIn("Validation requise", page)
        step_1 = re.search(r'<section id="etape-1".*?</section>', page, re.DOTALL)
        step_2 = re.search(r'<section id="etape-2".*?</section>', page, re.DOTALL)
        step_3 = re.search(r'<section id="etape-3".*?</section>', page, re.DOTALL)
        self.assertIsNotNone(step_1)
        self.assertIsNotNone(step_2)
        self.assertIsNotNone(step_3)
        self.assertEqual(step_1.group(0).count('data-figure-id='), 4)
        self.assertEqual(step_2.group(0).count('data-figure-id='), 14)
        self.assertEqual(step_3.group(0).count('data-figure-id='), 3)
        self.assertEqual(step_3.group(0).count('<a '), 3)
        self.assertNotIn("En maintenance", step_3.group(0))
        self.assertIn('id="demarche"', page)
        self.assertIn("Mise à jour · Acquisition · Qualité", page)
        self.assertIn("Mesures · Analyses", page)
        self.assertIn("Modélisation explicative", page)
        self.assertIn("Prévision", page)
        self.assertIn("Démarche datapredict", page)
        self.assertIn("sans solliciter le Raspberry Pi ni la station météo", page)

    def test_validated_thumbnail_bytes_are_unchanged(self) -> None:
        thumbnail_root = ROOT / "assets/img/demo-2-thumbnails"
        for identifier, expected_sha256 in VALIDATED_THUMBNAIL_SHA256.items():
            with self.subTest(identifier=identifier):
                payload = (thumbnail_root / f"{identifier}.webp").read_bytes()
                self.assertEqual(hashlib.sha256(payload).hexdigest(), expected_sha256)

    def test_public_pages_do_not_expose_internal_review_vocabulary(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        public_pages = tuple(
            (PAGE.parent / href).resolve()
            for href in re.findall(
                r'href="(\.\./assets/figures/demo-2/[^"]+\.html)"',
                page,
            )
        )
        self.assertEqual(len(public_pages), 18)
        forbidden = (
            "validation requise",
            "candidat de revue",
            "exécuté_non_validé",
            "agrégation legacy",
            "calculs legacy",
            "hors cluster",
            "two_views_only",
            "rotate_90_ccw",
            "revue de la géométrie",
        )

        for path in public_pages:
            with self.subTest(path=path.name):
                parser = VisibleTextParser()
                parser.feed(path.read_text(encoding="utf-8"))
                parser.close()
                public_text = parser.text.casefold()
                for term in forbidden:
                    self.assertNotIn(term, public_text)


if __name__ == "__main__":
    unittest.main()
