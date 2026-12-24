"""Locale key parity and a scan for leftover hardcoded UI copy."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EN = json.loads((ROOT / "frontend" / "src" / "i18n" / "en.json").read_text(encoding="utf-8"))
MK = json.loads((ROOT / "frontend" / "src" / "i18n" / "mk.json").read_text(encoding="utf-8"))
FRONT = ROOT / "frontend" / "src"

ALLOW_FILES = {
    "i18n/en.json",
    "i18n/mk.json",
    "i18n/scenarios.ts",
    "i18n/index.ts",
    "i18n/keys.ts",
    "i18n.ts",
}

# Phrases that must live in locale files, not in JSX/TS UI source.
BANNED = [
    "Run Simulation",
    "Save parameters",
    "Hospital status",
    "Medical transfers",
    "Water sources for helicopters",
    "No injected disruption",
    "Following ",
    "Stop simulation",
    "Exercise map of Skopje",
    "Could not create the copy",
    "Emergency fleet scheduling",
    "Accessible seats recorded",
]


def test_locale_keys_match_and_are_filled():
    assert sorted(EN) == sorted(MK)
    missing_en = [key for key, value in EN.items() if not str(value).strip()]
    missing_mk = [key for key, value in MK.items() if not str(value).strip()]
    assert not missing_en
    assert not missing_mk


def test_no_hardcoded_ui_copy_in_frontend():
    hits: list[str] = []
    for path in FRONT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"}:
            continue
        rel = path.relative_to(FRONT).as_posix()
        if rel in ALLOW_FILES or rel.startswith("i18n/"):
            continue
        text = path.read_text(encoding="utf-8")
        for phrase in BANNED:
            if phrase in text:
                hits.append(f"{rel}: {phrase!r}")
    assert hits == [], "\n".join(hits)


def test_backend_user_errors_are_codes():
    http = (ROOT / "backend" / "app" / "api" / "http.py").read_text(encoding="utf-8")
    assert "def fail(" in http
    leftover = re.findall(r'HTTPException\(\s*\d+\s*,\s*"[A-Za-z]', http)
    assert leftover == []
    for key in re.findall(r'fail\(\d+,\s*"([a-z0-9_]+)"', http):
        assert f"err_{key}" in EN, key
        assert f"err_{key}" in MK, key
