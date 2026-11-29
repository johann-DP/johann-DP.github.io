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
    "crack-recent": "cb249caa8121d8cba74bea4635b7d999331b99b8f53709305d89b00a79b422fc",
    "expansion-joint": "6d59c87d5c7d2acf5e3b2a165d8f0a97e9451eae7710713b9ca971de5e64eeb2",
    "retaining-wall-source-values": "45b728c5902cb6cfb1377e326f99d562b2715a09d6c32418e2cc554507e48428",
    "retaining-wall-extrema-hours": "660214dbc036a2cee1126119441d966a84d91e423b56334084a28ae0954facb9",
    "retaining-wall-median-day": "5926e081b393da2e25f1a88b16e6c482efbbd8d4d14a0f4570b36d88822b10b2",
    "weather-explorer": "a30df15fa619a79f2d3b7897706081c2405599315ed9b8b785418a3d390feff7",
    "weather-humidity": "3202f31607ac6f8650d57cf43a6db6431c9c05033b92fed1c92481eebc5ba7d7",
    "weather-light": "ef54f0183e7d687c3a87f20ea9353afad141678e1818adf4728b887a34d8adfa",
    "weather-pairplots": "a556232a0e4928fc5135fae7c8e69430c6f65e13b62297140242819bd536c46b",
    "weather-quality": "c01eef7d347246411170eb595cb5c41c7e8d864d92383ca92a84396413c213f3",
    "weather-rainfall": "436fa9f23a9a2f565672a899d8f6ce31f53d8ccdd777058728838fffc0c143b2",
    "weather-temperature": "00d6582abf63f1e97fc9b47276fe08070b5d257813d451105efbc548ae3c85ed",
    "weather-temperature-range": "70837776b9589b8604b641231c01806cf9bedf157a77c0543412b6184891039d",
    "weather-wind-direction": "577f16ec654d68a422dbe34c14875fa6027de8df2c09d48be50ef7fbfc120198",
    "weather-wind-speed": "af062daa8d26d7db53d7b8c7848b737bc9a85b599c4cf318a58aebd3e91d4fb2",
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
