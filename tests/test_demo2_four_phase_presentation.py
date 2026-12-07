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
    "wall-crack",
)

VALIDATED_THUMBNAIL_SHA256 = {
    "retaining-wall-processed": "a552bbbdce476a64a5935ce315935555b93f2832bcc3a4bf574d547a6e9e6415",
    "building-geometry": "01f364967c3ad258dfa6b21daf32d369dfdaef00c0cc8714d5fc14f1612b5abe",
    "crack-history": "5d235eec95df9e7cda1b49b20c28d44b87e82d5044b0654203cc3af39d687201",
    "crack-recent": "bebec3f48638a2c5e5a9fdc3512800210535c253eb658571922e9cd90c805c12",
    "expansion-joint": "6ce9e274383c2d8960bc091c592e03ccd3b0c6b2a774cf5ce917b3746c113ed3",
    "retaining-wall-source-values": "45b728c5902cb6cfb1377e326f99d562b2715a09d6c32418e2cc554507e48428",
    "retaining-wall-extrema-hours": "660214dbc036a2cee1126119441d966a84d91e423b56334084a28ae0954facb9",
    "retaining-wall-median-day": "f70c47fe36fc0317c49ea1f5f39318d210317a4a252d2119b071182e8a1ac224",
    "weather-explorer": "a30df15fa619a79f2d3b7897706081c2405599315ed9b8b785418a3d390feff7",
    "weather-humidity": "7b6930bf3ffa1bb2098419b203f12002fffdf3d632f587170a2a0749d30c1782",
    "weather-light": "039d8de9d9c82a0fe7fafe4af6a848b368ddf41c536c915317f3c45d6492cfdc",
    "weather-pairplots": "a556232a0e4928fc5135fae7c8e69430c6f65e13b62297140242819bd536c46b",
    "weather-quality": "c01eef7d347246411170eb595cb5c41c7e8d864d92383ca92a84396413c213f3",
    "weather-rainfall": "7dac5f90745b9e0418ff8ef06f6a026f2820042844eaaab1a7680c8a001c2a60",
    "weather-temperature": "382bd26ae271f3819af64be53dd02c0fcbdb92241c86d556dd8804366e9aaf6d",
    "weather-temperature-range": "2923bcc5c94f89f2a57bd1acc40b6a548a2f65fe8b198dbe4e2f77a50a1c48c7",
    "weather-wind-direction": "577f16ec654d68a422dbe34c14875fa6027de8df2c09d48be50ef7fbfc120198",
    "weather-wind-speed": "6b0d11637b25e50809e5f82918d8455d9e52ee4a22f4546a12881a12f18d52c0",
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
        self.assertIn('<a href="#etape-3">Étape 3 · Analyses et prévisions <span>4</span></a>', page)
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
        self.assertEqual(step_3.group(0).count('data-figure-id='), 4)
        self.assertEqual(step_3.group(0).count('<a '), 4)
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
