"""Shared helpers for the Helix7 ETL: cached HTTP, MariaDB access, text utils."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

ETL_DIR = Path(__file__).resolve().parent
CACHE_DIR = ETL_DIR / "cache"
OUT_DIR = Path(os.environ.get("HELIX7_OUT_DIR") or ETL_DIR / "out")
CACHE_DIR.mkdir(exist_ok=True)
OUT_DIR.mkdir(exist_ok=True)

MYSQL_HOST = os.environ.get("DBHOST", "db")
MYSQL_PORT = int(os.environ.get("DBPORT", "3306"))
MYSQL_DATABASE = os.environ.get("HELIX7_DBNAME", "helix7")
MYSQL_USER = os.environ.get("HELIX7_DBUSER", os.environ.get("DBUSER", ""))
MYSQL_PASSWORD = os.environ.get("HELIX7_DBPASS", os.environ.get("DBPASS", ""))

USER_AGENT = "Helix7-ETL/0.2 (GPCRome atlas; research use)"

# Be a good citizen: these are free public APIs with no auth.
DEFAULT_DELAY = 0.15


def get_db():
    import mysql.connector  # imported lazily so analysis scripts run without it

    return mysql.connector.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DATABASE,
        connection_timeout=8,
    )


def _cache_path(url: str, params: dict | None) -> Path:
    key = url + json.dumps(params or {}, sort_keys=True)
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", url.split("//", 1)[-1])[:70].strip("-")
    return CACHE_DIR / f"{slug}-{digest}.json"


def fetch_json(
    url: str,
    params: dict | None = None,
    *,
    headers: dict | None = None,
    use_cache: bool = True,
    timeout: float = 90.0,
    retries: int = 3,
    delay: float = DEFAULT_DELAY,
) -> Any:
    """GET JSON with an on-disk cache so re-runs are free and reproducible."""
    path = _cache_path(url, params)
    if use_cache and path.exists():
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            path.unlink(missing_ok=True)

    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url, params=params, headers=hdrs)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()
            path.write_text(json.dumps(data))
            time.sleep(delay)
            return data
        except Exception as exc:  # noqa: BLE001 - retry on anything transient
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    print(f"  ! fetch failed after {retries} tries: {url} ({last_err})")
    return None


def post_json(
    url: str,
    payload: dict,
    *,
    use_cache: bool = True,
    timeout: float = 90.0,
    retries: int = 3,
    empty_ok: bool = False,
) -> Any:
    """POST JSON (for GraphQL endpoints) with the same disk cache.

    empty_ok: treat HTTP 204 (RCSB search: no hits) as an empty result.
    """
    path = _cache_path(url, payload)
    if use_cache and path.exists():
        try:
            cached = json.loads(path.read_text())
            if not (isinstance(cached, dict) and cached.get("errors") and not any((cached.get("data") or {}).values())):
                return cached
            path.unlink(missing_ok=True)
        except json.JSONDecodeError:
            path.unlink(missing_ok=True)

    hdrs = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.post(url, json=payload, headers=hdrs)
            if empty_ok and resp.status_code == 204:
                data = {}
                path.write_text(json.dumps(data))
                time.sleep(DEFAULT_DELAY)
                return data
            resp.raise_for_status()
            data = resp.json()
            # A GraphQL server error arrives as HTTP 200 with "errors" and no
            # data. It is a failed request: retry it and never cache it.
            if isinstance(data, dict) and data.get("errors") and not any((data.get("data") or {}).values()):
                raise RuntimeError(f"GraphQL error: {str(data['errors'])[:200]}")
            path.write_text(json.dumps(data))
            time.sleep(DEFAULT_DELAY)
            return data
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    print(f"  ! POST failed after {retries} tries: {url} ({last_err})")
    return None


TAG_RE = re.compile(r"<[^>]+>")
SUB_RE = re.compile(r"<sub>(.*?)</sub>", re.IGNORECASE | re.DOTALL)
_SUBSCRIPT = {
    "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄",
    "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉",
    "+": "₊", "-": "₋", "a": "ₐ", "e": "ₑ",
}


def _to_subscript(match: re.Match) -> str:
    inner = TAG_RE.sub("", match.group(1))
    # Only convert when every character has a subscript form (e.g. "2", "1A");
    # otherwise keep the plain text so nothing is dropped.
    if inner and all(ch in _SUBSCRIPT for ch in inner):
        return "".join(_SUBSCRIPT[ch] for ch in inner)
    return inner


def strip_html(text: str | None) -> str:
    """Turn GPCRdb name markup into readable plain text.

    Names carry HTML: subscript tags (5-HT<sub>1A</sub>) and Greek-letter
    entities (&beta;<sub>2</sub>-adrenoceptor). We convert subscripts to Unicode
    subscript characters, decode entities to their real glyphs (β, α, …), strip
    any remaining tags, and normalise whitespace.
    """
    if not text:
        return ""
    text = SUB_RE.sub(_to_subscript, text)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def write_out(name: str, data: Any) -> Path:
    path = OUT_DIR / name
    path.write_text(json.dumps(data, indent=1))
    print(f"  -> wrote {path.relative_to(ETL_DIR)} ({len(json.dumps(data)) / 1e6:.1f} MB)")
    return path


def read_out(name: str) -> Any:
    path = OUT_DIR / name
    if not path.exists():
        raise SystemExit(f"missing {path}; run the earlier ETL stage first")
    return json.loads(path.read_text())


# --------------------------------------------------------------------------- #
# ChEMBL (a local MySQL/MariaDB load of one ChEMBL release)
# --------------------------------------------------------------------------- #

CHEMBL_DATABASE = os.environ.get("HELIX7_CHEMBL_DB", os.environ.get("CHEMBL_DB", ""))


def get_chembl_db():
    """Read-only connection to a local load of a ChEMBL release.

    Set HELIX7_CHEMBL_DB (or CHEMBL_DB) to the schema name; host and credentials
    default to the Helix7 database server and can be overridden with
    HELIX7_CHEMBL_DBHOST / _DBPORT / _DBUSER / _DBPASS.
    """
    import mysql.connector

    if not CHEMBL_DATABASE:
        raise SystemExit("set HELIX7_CHEMBL_DB to the schema of a local ChEMBL load")
    return mysql.connector.connect(
        host=os.environ.get("HELIX7_CHEMBL_DBHOST", MYSQL_HOST),
        port=int(os.environ.get("HELIX7_CHEMBL_DBPORT", MYSQL_PORT)),
        user=os.environ.get("HELIX7_CHEMBL_DBUSER", MYSQL_USER),
        password=os.environ.get("HELIX7_CHEMBL_DBPASS", MYSQL_PASSWORD),
        database=CHEMBL_DATABASE,
        connection_timeout=20,
    )


# --------------------------------------------------------------------------- #
# Release manifest: which upstream version every stage actually read
# --------------------------------------------------------------------------- #

MANIFEST = "manifest.json"


def record_source(key: str, **info: Any) -> None:
    """Record the upstream version/date a stage read, in out/manifest.json."""
    path = OUT_DIR / MANIFEST
    data = json.loads(path.read_text()) if path.exists() else {}
    data.setdefault("sources", {})[key] = info
    path.write_text(json.dumps(data, indent=1, sort_keys=True))
    print(f"  manifest: {key} = {json.dumps(info, sort_keys=True)[:200]}")


def record_report(key: str, value: Any) -> None:
    """Record a build-time count or report (merge, withheld, mapping …)."""
    path = OUT_DIR / MANIFEST
    data = json.loads(path.read_text()) if path.exists() else {}
    data.setdefault("reports", {})[key] = value
    path.write_text(json.dumps(data, indent=1, sort_keys=True))


def read_manifest() -> dict:
    path = OUT_DIR / MANIFEST
    return json.loads(path.read_text()) if path.exists() else {}


def fetch_text(url: str, *, timeout: float = 120.0, retries: int = 3) -> str | None:
    """GET a text resource (no cache); None on failure."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    print(f"  ! fetch failed after {retries} tries: {url} ({last_err})")
    return None


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #

_NAME_KEEP = re.compile(r"[^0-9a-z\u03b1-\u03c9]+")
_GREEK = {"alpha": "\u03b1", "beta": "\u03b2", "gamma": "\u03b3", "delta": "\u03b4"}


def norm_name(name: str | None) -> str:
    """Compound name normalised for matching: case, whitespace and punctuation
    removed; HTML markup stripped. Returns "" for names that are identifiers
    rather than names (CHEMBL…, CID …, SID …)."""
    if not name:
        return ""
    text = strip_html(name).casefold()
    if re.fullmatch(r"(chembl\d+|[cs]id\s*\d+)", text.strip()):
        return ""
    return _NAME_KEEP.sub("", text)


def p_from_nm(value_nm: float | None) -> float | None:
    import math

    if value_nm is None or value_nm <= 0:
        return None
    return 9 - math.log10(value_nm)
