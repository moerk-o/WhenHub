"""Test that every config/options flow field has a help text (data_description).

Home Assistant shows data_description as helper text below each form field.
These tests make sure no field is left without one, in English and German,
and that both translation files stay structurally identical.
"""
import json
from pathlib import Path

import pytest

TRANSLATIONS_DIR = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "whenhub"
    / "translations"
)
LANGUAGES = ["en", "de"]
FLOWS = ["config", "options"]


def _load(lang: str) -> dict:
    return json.loads((TRANSLATIONS_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def _key_paths(node, prefix: str = "") -> set[str]:
    """Return all dotted key paths of a nested dict."""
    if not isinstance(node, dict):
        return {prefix}
    paths: set[str] = set()
    for key, value in node.items():
        paths |= _key_paths(value, f"{prefix}.{key}" if prefix else key)
    return paths


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_field_has_a_data_description(lang):
    """Every field in a step's data has a non-empty data_description."""
    translations = _load(lang)
    missing = []
    for flow in FLOWS:
        for step_id, step in translations[flow]["step"].items():
            descriptions = step.get("data_description", {})
            for field in step.get("data", {}):
                if not str(descriptions.get(field, "")).strip():
                    missing.append(f"{flow}.{step_id}.{field}")
    assert not missing, f"{lang}: fields without data_description: {missing}"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_no_orphaned_data_description(lang):
    """Every data_description belongs to a field that has a data label."""
    translations = _load(lang)
    orphaned = []
    for flow in FLOWS:
        for step_id, step in translations[flow]["step"].items():
            data = step.get("data", {})
            for field in step.get("data_description", {}):
                if field not in data:
                    orphaned.append(f"{flow}.{step_id}.{field}")
    assert not orphaned, f"{lang}: data_description without data label: {orphaned}"


def test_en_and_de_have_identical_keys():
    """English and German translation files have the same key structure."""
    en_keys = _key_paths(_load("en"))
    de_keys = _key_paths(_load("de"))
    assert en_keys - de_keys == set(), f"missing in de: {sorted(en_keys - de_keys)}"
    assert de_keys - en_keys == set(), f"missing in en: {sorted(de_keys - en_keys)}"
