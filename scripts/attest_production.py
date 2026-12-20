#!/usr/bin/env python3
"""Attest that deployed demonstration files match the versioned site tree."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import time
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import import_nerivane_v2_release as nerivane_v2


FIGURE_ROOT = PurePosixPath("assets/figures/demo-2")
FIGURE_MANIFESTS = (
    FIGURE_ROOT / "content-manifest.json",
    FIGURE_ROOT / "weather/content-manifest.json",
)
THUMBNAIL_ROOT = PurePosixPath("assets/img/demo-2-thumbnails")
M12_THUMBNAIL_NAMES = (
    "tested-factors.webp",
    "recent-crack-forecasts.webp",
    "pruning-follow-up.webp",
    "wall-crack.webp",
)
THUMBNAIL_NAMES = (
    "building-geometry.webp",
    "crack-history.webp",
    "crack-recent.webp",
    "expansion-joint.webp",
    "retaining-wall-source-values.webp",
    "retaining-wall-processed.webp",
    "retaining-wall-extrema-hours.webp",
    "retaining-wall-median-day.webp",
    "weather-temperature.webp",
    "weather-temperature-range.webp",
    "weather-humidity.webp",
    "weather-light.webp",
    "weather-rainfall.webp",
    "weather-wind-speed.webp",
    "weather-wind-direction.webp",
    "weather-pairplots.webp",
    "weather-explorer.webp",
    "weather-quality.webp",
    *M12_THUMBNAIL_NAMES,
)
M12_ROOT = PurePosixPath("assets/analyses/demo-2/m12")
M12_INTEGRATION_PATHS = (
    M12_ROOT / "assets/demo-fissures.css",
    M12_ROOT / "assets/factors-impact.css",
    M12_ROOT / "assets/factors-impact.js",
    M12_ROOT / "assets/forecast-impact.css",
    M12_ROOT / "assets/forecast-impact.js",
    M12_ROOT / "assets/logo-datapredict.png",
    M12_ROOT / "assets/m12-live.js",
    M12_ROOT / "assets/m12.css",
    M12_ROOT / "assets/m12.js",
    M12_ROOT / "assets/plotly.min.js",
    M12_ROOT / "assets/plotly.min.js.LICENSE.txt",
    M12_ROOT / "assets/pruning-follow-data.js",
    M12_ROOT / "assets/pruning-follow.css",
    M12_ROOT / "assets/pruning-follow.js",
    M12_ROOT / "assets/site.css",
    M12_ROOT / "assets/wall-chronology.css",
    M12_ROOT / "assets/wall-chronology.js",
    M12_ROOT / "assets/wall-crack.css",
    M12_ROOT / "assets/wall-crack.js",
    M12_ROOT / "assets/wall-series.js",
    M12_ROOT / "data/factors-readable.json",
    M12_ROOT / "data/factors-wall.json",
    M12_ROOT / "data/factors.json",
    M12_ROOT / "data/forecast.json",
    M12_ROOT / "data/pruning.json",
    M12_ROOT / "pages/factors.html",
    M12_ROOT / "pages/forecast.html",
    M12_ROOT / "pages/pruning.html",
    M12_ROOT / "pages/wall-crack.html",
)
INTEGRATION_PATHS = (
    PurePosixPath("assets/js/demo2-crack-analysis.js"),
    PurePosixPath("assets/js/demo2-extrema-analysis.js"),
    PurePosixPath("demonstrations/fissures.html"),
    PurePosixPath("assets/js/demo-fissures.js"),
    PurePosixPath("assets/js/demo2-weather-clock.js"),
    PurePosixPath("assets/css/demo-fissures.css"),
    FIGURE_ROOT / "content-manifest.json",
    FIGURE_ROOT / "weather/content-manifest.json",
    PurePosixPath("sitemap.xml"),
    *M12_INTEGRATION_PATHS,
    *(THUMBNAIL_ROOT / name for name in THUMBNAIL_NAMES),
)
NERIVANE_INTEGRATION_PATHS = (
    PurePosixPath("demonstrations/nerivane-distribution.html"),
    PurePosixPath("assets/data/nerivane-governance-replay.json"),
    PurePosixPath("assets/js/demo-nerivane.js"),
    PurePosixPath("assets/css/demo-nerivane.css"),
    PurePosixPath("demonstrations.html"),
)
LLM_INTEGRATION_PATHS = (
    PurePosixPath("demonstrations/llm-local.html"),
    PurePosixPath("assets/js/audience-counter.js"),
)
LLM_BUNDLE_ROOT = PurePosixPath("assets/llm-local")
LLM_CHECKSUMS = LLM_BUNDLE_ROOT / "SHA256SUMS"
NERIVANE_BUNDLE_ROOT = PurePosixPath("assets/nerivane-public-v1")
NERIVANE_CHECKSUMS = NERIVANE_BUNDLE_ROOT / "SHA256SUMS"
EXPECTED_FIGURE_COUNT = 18
CHUNK_SIZE = 1024 * 1024


class AttestationError(RuntimeError):
    """The expected tree or its deployed representation is not attestable."""


@dataclass(frozen=True)
class ExpectedFile:
    path: PurePosixPath
    sha256: str
    size_bytes: int
    category: str


@dataclass(frozen=True)
class ObservedFile:
    sha256: str
    size_bytes: int


def _digest_file(path: Path) -> ObservedFile:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
            size += len(chunk)
    return ObservedFile(digest.hexdigest(), size)


def _repository_path(root: Path, relative: PurePosixPath) -> Path:
    if relative.is_absolute() or ".." in relative.parts:
        raise AttestationError(f"chemin attendu non sûr : {relative}")
    candidate = (root / Path(*relative.parts)).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise AttestationError(f"chemin attendu hors dépôt : {relative}") from exc
    return candidate


def _load_manifest(root: Path, relative: PurePosixPath) -> list[ExpectedFile]:
    manifest_path = _repository_path(root, relative)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AttestationError(f"manifeste local illisible : {relative} : {exc}") from exc

    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise AttestationError(f"manifeste local sans liste de fichiers : {relative}")

    expected: list[ExpectedFile] = []
    manifest_directory = relative.parent
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("role") != "responsive_html_master":
            continue
        entry_path = entry.get("path")
        sha256 = entry.get("sha256")
        size_bytes = entry.get("size_bytes")
        if (
            not isinstance(entry_path, str)
            or not isinstance(sha256, str)
            or len(sha256) != 64
            or not isinstance(size_bytes, int)
            or isinstance(size_bytes, bool)
            or size_bytes < 0
        ):
            raise AttestationError(f"entrée de maître invalide dans {relative}")
        deployed_path = manifest_directory / PurePosixPath(entry_path)
        if deployed_path.suffix.lower() not in {".html", ".htm"}:
            raise AttestationError(f"maître non HTML dans {relative} : {entry_path}")
        local_path = _repository_path(root, deployed_path)
        if not local_path.is_file():
            raise AttestationError(f"maître local absent : {deployed_path}")
        observed = _digest_file(local_path)
        if observed.sha256 != sha256 or observed.size_bytes != size_bytes:
            raise AttestationError(
                f"maître local divergent de {relative} : {deployed_path} "
                f"(sha256={observed.sha256}, taille={observed.size_bytes})"
            )
        expected.append(ExpectedFile(deployed_path, sha256, size_bytes, "figure"))
    return expected


def _expected_local_file(
    root: Path,
    relative: PurePosixPath,
    category: str,
) -> ExpectedFile:
    local_path = _repository_path(root, relative)
    if not local_path.is_file() or local_path.is_symlink():
        raise AttestationError(f"fichier local absent ou non sûr : {relative}")
    observed = _digest_file(local_path)
    return ExpectedFile(relative, observed.sha256, observed.size_bytes, category)


def _load_checksum_subtree(
    root: Path,
    subtree: PurePosixPath,
    checksum_relative: PurePosixPath,
    category: str,
) -> list[ExpectedFile]:
    subtree_path = _repository_path(root, subtree)
    checksum_path = _repository_path(root, checksum_relative)
    if (
        not subtree_path.is_dir()
        or subtree_path.is_symlink()
        or not checksum_path.is_file()
        or checksum_path.is_symlink()
    ):
        raise AttestationError(f"sous-arbre local absent ou non sûr : {subtree}")
    try:
        lines = checksum_path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise AttestationError(f"sommes locales illisibles : {checksum_relative} : {exc}") from exc
    if not lines:
        raise AttestationError(f"sommes locales vides : {checksum_relative}")

    entries: dict[PurePosixPath, str] = {}
    ordered: list[str] = []
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2:
            raise AttestationError(f"ligne SHA-256 invalide dans {checksum_relative}")
        digest, raw_relative = parts
        payload_relative = PurePosixPath(raw_relative)
        if (
            len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or not raw_relative
            or "\\" in raw_relative
            or payload_relative.is_absolute()
            or payload_relative.as_posix() != raw_relative
            or any(part in {"", ".", ".."} for part in payload_relative.parts)
            or payload_relative in entries
        ):
            raise AttestationError(f"ligne SHA-256 invalide dans {checksum_relative}")
        entries[payload_relative] = digest
        ordered.append(raw_relative)
    if ordered != sorted(ordered):
        raise AttestationError(f"sommes locales non triées : {checksum_relative}")

    actual_files: set[PurePosixPath] = set()
    for path in subtree_path.rglob("*"):
        try:
            metadata = path.lstat()
        except OSError as exc:
            raise AttestationError(f"entrée locale illisible dans {subtree}") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise AttestationError(f"lien symbolique interdit dans {subtree}")
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise AttestationError(f"entrée locale non régulière dans {subtree}")
        actual_files.add(PurePosixPath(path.relative_to(subtree_path).as_posix()))
    if actual_files != set(entries) | {PurePosixPath(checksum_relative.name)}:
        raise AttestationError(f"inventaire local divergent des sommes : {subtree}")

    expected: list[ExpectedFile] = []
    for payload_relative, digest in entries.items():
        deployed_path = subtree / payload_relative
        local_path = _repository_path(root, deployed_path)
        observed = _digest_file(local_path)
        if observed.sha256 != digest:
            raise AttestationError(f"empreinte locale divergente : {deployed_path}")
        expected.append(
            ExpectedFile(deployed_path, digest, observed.size_bytes, category)
        )
    expected.append(_expected_local_file(root, checksum_relative, category))
    return expected


def _load_staged_nerivane_v2(root: Path) -> list[ExpectedFile]:
    try:
        release_ids = nerivane_v2.verify_imported_releases(site_root=root)
    except nerivane_v2.NerivaneReleaseImportError as exc:
        raise AttestationError(f"import Nérivane V2 local invalide : {exc.code}") from exc
    collection = PurePosixPath(nerivane_v2.DESTINATION_RELATIVE)
    expected: list[ExpectedFile] = []
    for release_id in release_ids:
        release_relative = collection / release_id
        release_root = _repository_path(root, release_relative)
        for path in sorted(release_root.rglob("*")):
            if path.is_file():
                relative = release_relative / PurePosixPath(
                    path.relative_to(release_root).as_posix()
                )
                expected.append(
                    _expected_local_file(root, relative, "nerivane_v2_staged")
                )
    return expected


def load_expected_files(root: Path) -> tuple[ExpectedFile, ...]:
    """Load and validate the closed set of figures and integration assets."""
    root = root.resolve()
    figures = [
        expected
        for manifest in FIGURE_MANIFESTS
        for expected in _load_manifest(root, manifest)
    ]
    figure_paths = [expected.path for expected in figures]
    if len(figures) != EXPECTED_FIGURE_COUNT or len(set(figure_paths)) != len(figures):
        raise AttestationError(
            f"exactement {EXPECTED_FIGURE_COUNT} maîtres HTML uniques attendus, "
            f"trouvé : {len(figures)} ({len(set(figure_paths))} uniques)"
        )

    restart_name = "retaining-wall-restart.js"
    restart = FIGURE_ROOT / restart_name
    manifest = json.loads(_repository_path(root, FIGURE_MANIFESTS[0]).read_bytes())
    matches = [f for f in manifest["files"] if f.get("path") == restart_name]
    master_path = FIGURE_ROOT / "retaining-wall-sensor-processed-v2.html"
    master = _repository_path(root, master_path).read_bytes()
    companions = []
    if matches or (root / restart).exists() or restart_name.encode() in master:
        if len(matches) != 1 or matches[0].get("role") != "restart_series_data":
            raise AttestationError("série de reprise du comparateur absente du manifeste")
        expected_restart = _expected_local_file(root, restart, "demo2_integration")
        if (matches[0].get("sha256") != expected_restart.sha256
                or matches[0].get("size_bytes") != expected_restart.size_bytes):
            raise AttestationError("série de reprise du comparateur divergente du manifeste")
        companions.append(expected_restart)
    integrations = [
        _expected_local_file(root, relative, "demo2_integration")
        for relative in INTEGRATION_PATHS
    ]
    nerivane_integrations = [
        _expected_local_file(root, relative, "nerivane_integration")
        for relative in NERIVANE_INTEGRATION_PATHS
    ]
    nerivane_bundle = _load_checksum_subtree(
        root,
        NERIVANE_BUNDLE_ROOT,
        NERIVANE_CHECKSUMS,
        "nerivane_bundle",
    )
    nerivane_v2_staged = _load_staged_nerivane_v2(root)
    llm_integrations = [
        _expected_local_file(root, relative, "llm_integration")
        for relative in LLM_INTEGRATION_PATHS
    ]
    llm_bundle = _load_checksum_subtree(root, LLM_BUNDLE_ROOT, LLM_CHECKSUMS, "llm_bundle")

    all_expected = (
        *figures,
        *integrations,
        *companions,
        *nerivane_integrations,
        *nerivane_bundle,
        *nerivane_v2_staged,
        *llm_integrations,
        *llm_bundle,
    )
    all_paths = [expected.path for expected in all_expected]
    if len(set(all_paths)) != len(all_paths):
        raise AttestationError("chemin dupliqué dans l’inventaire d’attestation")
    return tuple(all_expected)


def _download_digest(url: str, timeout_seconds: float) -> ObservedFile:
    request = Request(url, headers={"User-Agent": "datapredict-production-attestation/1"})
    digest = hashlib.sha256()
    size = 0
    with urlopen(request, timeout=timeout_seconds) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise AttestationError(f"HTTP {status} pour {url}")
        while chunk := response.read(CHUNK_SIZE):
            digest.update(chunk)
            size += len(chunk)
    return ObservedFile(digest.hexdigest(), size)


def _remote_url(base_url: str, path: PurePosixPath) -> str:
    return f"{base_url.rstrip('/')}/{quote(path.as_posix(), safe='/')}"


def attest(
    root: Path,
    base_url: str,
    *,
    attempts: int = 1,
    retry_delay_seconds: float = 0,
    timeout_seconds: float = 45,
) -> tuple[ExpectedFile, ...]:
    """Verify every expected file, retrying each failed observation a bounded amount."""
    if attempts < 1:
        raise AttestationError("attempts doit être supérieur ou égal à 1")
    if retry_delay_seconds < 0 or timeout_seconds <= 0:
        raise AttestationError("les délais doivent être positifs")

    expected_files = load_expected_files(root)
    for expected in expected_files:
        url = _remote_url(base_url, expected.path)
        last_error = "échec non précisé"
        for attempt in range(1, attempts + 1):
            try:
                observed = _download_digest(url, timeout_seconds)
                if (
                    observed.sha256 == expected.sha256
                    and observed.size_bytes == expected.size_bytes
                ):
                    print(
                        f"OK {expected.category} {expected.path} "
                        f"sha256={observed.sha256} taille={observed.size_bytes}"
                    )
                    break
                last_error = (
                    f"contenu divergent : sha256 attendu={expected.sha256}, "
                    f"observé={observed.sha256}; taille attendue={expected.size_bytes}, "
                    f"observée={observed.size_bytes}"
                )
            except (AttestationError, HTTPError, URLError, OSError) as exc:
                last_error = f"téléchargement impossible : {exc}"

            if attempt < attempts:
                time.sleep(retry_delay_seconds)
        else:
            raise AttestationError(
                f"{expected.path} non attesté après {attempts} tentative(s) : {last_error}"
            )
    return expected_files


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="racine du dépôt contenant les attentes versionnées",
    )
    parser.add_argument(
        "--base-url",
        default="https://www.datapredict.org",
        help="origine HTTPS à attester",
    )
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--retry-delay-seconds", type=float, default=0)
    parser.add_argument("--timeout-seconds", type=float, default=45)
    parser.add_argument("--source-commit", help="SHA Git exact du contenu déployé")
    parser.add_argument("--pages-run-id", default="")
    parser.add_argument("--attestation-run-id", default="")
    parser.add_argument("--receipt", type=Path, help="reçu JSON, créé seulement après succès")
    parser.add_argument("--summary-path", type=Path, help="résumé final du contrôle GitHub")
    return parser


def _verified_source_commit(root: Path, source_commit: str) -> str:
    if len(source_commit) != 40 or any(c not in "0123456789abcdef" for c in source_commit):
        raise AttestationError("SHA source invalide")
    try:
        actual = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.PIPE
        ).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise AttestationError("commit du checkout impossible à vérifier") from exc
    if actual != source_commit:
        raise AttestationError("le checkout ne correspond pas au commit déployé attendu")
    return actual


def _run_identifier(raw: str, name: str) -> int | None:
    if raw == "":
        return None
    if not raw.isascii() or not raw.isdecimal() or int(raw) <= 0:
        raise AttestationError(f"identifiant {name} invalide")
    return int(raw)


def build_receipt(
    expected: tuple[ExpectedFile, ...],
    *,
    source_commit: str,
    base_url: str,
    pages_run_id: int | None,
    attestation_run_id: int,
) -> dict[str, object]:
    inventory = [
        {"path": item.path.as_posix(), "sha256": item.sha256,
         "size_bytes": item.size_bytes, "category": item.category}
        for item in sorted(expected, key=lambda item: item.path.as_posix())
    ]
    inventory_bytes = json.dumps(
        inventory, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")
    return {
        "schema_version": "production-attestation/1",
        "status": "ATTESTED",
        "source_commit": source_commit,
        "pages_run_id": pages_run_id,
        "attestation_run_id": attestation_run_id,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "base_url": base_url.rstrip("/"),
        "file_count": len(expected),
        "byte_count": sum(item.size_bytes for item in expected),
        "inventory_sha256": hashlib.sha256(inventory_bytes).hexdigest(),
    }


def main(argv: Iterable[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.receipt is not None and not args.source_commit:
            raise AttestationError("un reçu nécessite le commit source vérifié")
        if args.receipt is not None and args.receipt.exists():
            raise AttestationError("le chemin du reçu existe déjà")
        if args.source_commit:
            _verified_source_commit(args.root, args.source_commit)
        pages_run_id = _run_identifier(args.pages_run_id, "Pages")
        attestation_run_id = _run_identifier(args.attestation_run_id, "attestation")
        if args.receipt is not None and attestation_run_id is None:
            raise AttestationError("un reçu nécessite l’identifiant du contrôle GitHub")
        expected = attest(
            args.root,
            args.base_url,
            attempts=args.attempts,
            retry_delay_seconds=args.retry_delay_seconds,
            timeout_seconds=args.timeout_seconds,
        )
        if args.receipt is not None:
            receipt = build_receipt(
                expected,
                source_commit=args.source_commit,
                base_url=args.base_url,
                pages_run_id=pages_run_id,
                attestation_run_id=attestation_run_id,
            )
            with args.receipt.open("x", encoding="utf-8") as handle:
                json.dump(receipt, handle, sort_keys=True, ensure_ascii=True)
                handle.write("\n")
        if args.summary_path is not None:
            with args.summary_path.open("a", encoding="utf-8") as handle:
                handle.write(
                    "## Publication vérifiée\n\n"
                    f"Les **{len(expected)} fichiers** contrôlés en production "
                    "correspondent exactement au contenu versionné.\n\n"
                    f"Commit vérifié : `{args.source_commit or 'non fourni'}`.\n\n"
                    "Ce contrôle vérifie la publication des fichiers, "
                    "pas la validité scientifique des conclusions.\n"
                )
    except (AttestationError, OSError) as exc:
        print(f"ATTESTATION_FAILED: {exc}", file=sys.stderr)
        return 1

    category_counts = {
        category: sum(item.category == category for item in expected)
        for category in (
            "figure",
            "demo2_integration",
            "nerivane_integration",
            "nerivane_bundle",
            "nerivane_v2_staged",
            "llm_integration",
            "llm_bundle",
        )
    }
    total_size = sum(item.size_bytes for item in expected)
    print(
        "ATTESTATION_OK "
        f"figures={category_counts['figure']} "
        f"demo2_integration={category_counts['demo2_integration']} "
        f"nerivane_integration={category_counts['nerivane_integration']} "
        f"nerivane_bundle={category_counts['nerivane_bundle']} "
        f"nerivane_v2_staged={category_counts['nerivane_v2_staged']} "
        f"llm_integration={category_counts['llm_integration']} "
        f"llm_bundle={category_counts['llm_bundle']} "
        f"fichiers={len(expected)} octets={total_size} base={args.base_url.rstrip('/')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
