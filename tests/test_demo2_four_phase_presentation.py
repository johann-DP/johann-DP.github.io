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
    "retaining-wall-processed": "adc490fa9872bcbdf421a86219dfc6de60f175ccf82f8aa549a215643a533488",
    "building-geometry": "01f364967c3ad258dfa6b21daf32d369dfdaef00c0cc8714d5fc14f1612b5abe",
    "crack-history": "5d235eec95df9e7cda1b49b20c28d44b87e82d5044b0654203cc3af39d687201",
    "crack-recent": "ec19666bedab4075754dc8f56d53c975127cf734c3667f5bfcab873f2239975c",
    "expansion-joint": "905e4b2cf73dd604d3280a94c0453b7aa103707c507d5126761e963555794fbb",
    "retaining-wall-source-values": "2953b4f3d823d6d1bd283695c35dc0331806ab81e15eccdfa0290cfec1647415",
    "retaining-wall-extrema-hours": "2035ccdfdb6ae81e9538071053f0ec642b2a539cd7aa78c24e012c136a60818a",
    "retaining-wall-median-day": "88fc07a08eb69b06ff7556c6f305188c58d96b593138bfcbd214a6821ce9c3f4",
    "weather-explorer": "d82e92ad24b6357fbb6e13f44b6ff4490a6b3806ab67452fee197f07c6492f10",
    "weather-humidity": "ddd10522a1aca06bf3807c205fe6b35d0b31d9e358a7864ca485b4715ddc5efe",
    "weather-light": "8d58592ec4f78894a0be0aaa89ca0fd8234f8acbb591d631f820651250ee6f50",
    "weather-pairplots": "448c44207115c55c570f162892ffe314b1de5904bc5269843deea2159cfb37b7",
    "weather-quality": "19edfb5f7ebb16294605d987cb50955ed081d3c207aae79505e7df4284cca421",
    "weather-rainfall": "48836fbd5a76e104fc3e13b162b2c476d9d77f3887fd5786e326ffd25067b791",
    "weather-temperature": "f60366e7b25f303b7b032ad486e307cb2ef2376e59ed3f7ee34207430ca5a6f4",
    "weather-temperature-range": "57b1f9af90c68b983f8738ea232a928aad1707c17c128dcf75ffc130c3e620ac",
    "weather-wind-direction": "9ef3e3a28267107ad5e7b946e6588950463d304f21bb169073d0df56a312f6f9",
    "weather-wind-speed": "f80b50b93fc7cc15445539473e5154420f727baad26399a346a160a267232ac3",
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
