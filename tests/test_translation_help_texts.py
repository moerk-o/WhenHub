"""Test that every config/options flow field has a help text (data_description).

Home Assistant shows data_description as helper text below each form field.
These tests make sure no field is left without one, in English and German,
and that both translation files stay structurally identical.

The service tests check that services.yaml and the "services", "selector" and
"exceptions" blocks of both languages describe the same fields, options and
error keys (#25: the cp_* fields of create_event and update_event).
"""
import json
import re
from pathlib import Path

import pytest
import yaml

from custom_components.whenhub.cp_validation import CP_FIELDS

INTEGRATION_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "whenhub"
TRANSLATIONS_DIR = INTEGRATION_DIR / "translations"
SERVICES_YAML = INTEGRATION_DIR / "services.yaml"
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


# =============================================================================
# Services (services.yaml <-> translations)
# =============================================================================

# Error keys raised by cp_validation, with the placeholders each message uses
CP_EXCEPTION_PLACEHOLDERS = {
    "cp_invalid_freq": {"value"},
    "cp_invalid_interval": {"value"},
    "cp_invalid_dtstart": {"value"},
    "cp_invalid_month": {"value"},
    "cp_invalid_day_rule": {"value"},
    "cp_invalid_byday_pos": {"value"},
    "cp_invalid_weekday": {"value"},
    "cp_invalid_monthday": {"value"},
    "cp_invalid_byday_list": {"value"},
    "cp_field_not_applicable": {"field", "freq"},
    "cp_invalid_end_type": {"value"},
    "cp_invalid_until": {"value"},
    "cp_invalid_count": {"value"},
    "cp_no_occurrences": set(),
}


def _services_yaml() -> dict:
    return yaml.safe_load(SERVICES_YAML.read_text(encoding="utf-8"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_service_fields_match_services_yaml(lang):
    """Every service field in services.yaml has a translation, and vice versa."""
    services = _services_yaml()
    translated = _load(lang)["services"]
    assert set(translated) == set(services)
    for service, spec in services.items():
        yaml_fields = set(spec.get("fields", {}))
        lang_fields = set(translated[service].get("fields", {}))
        assert yaml_fields - lang_fields == set(), f"{lang}.{service}: untranslated"
        assert lang_fields - yaml_fields == set(), f"{lang}.{service}: orphaned"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_service_field_has_name_and_description(lang):
    """Service fields carry a non-empty name and description."""
    missing = [
        f"{service}.{field}.{key}"
        for service, spec in _load(lang)["services"].items()
        for field, texts in spec.get("fields", {}).items()
        for key in ("name", "description")
        if not str(texts.get(key, "")).strip()
    ]
    assert not missing, f"{lang}: service fields without text: {missing}"


@pytest.mark.parametrize("service", ["create_event", "update_event"])
def test_cp_fields_offered_by_create_and_update(service):
    """Both services describe all custom pattern fields in services.yaml."""
    fields = _services_yaml()[service]["fields"]
    assert set(CP_FIELDS) <= set(fields)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_service_select_options_are_translated(lang):
    """Each option of a translated select in services.yaml has a label."""
    selectors = _load(lang)["selector"]
    missing = []
    for service, spec in _services_yaml().items():
        for field, field_spec in spec.get("fields", {}).items():
            select = (field_spec.get("selector") or {}).get("select")
            if not select or "translation_key" not in select:
                continue
            labels = selectors.get(select["translation_key"], {}).get("options", {})
            missing += [
                f"{service}.{field}: {option}"
                for option in select["options"]
                if str(option) not in labels
            ]
    assert not missing, f"{lang}: select options without label: {missing}"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_cp_exceptions_have_expected_placeholders(lang):
    """Every cp_validation error key has a message with exactly its placeholders."""
    exceptions = _load(lang)["exceptions"]
    for key, placeholders in CP_EXCEPTION_PLACEHOLDERS.items():
        assert key in exceptions, f"{lang}: exception {key} missing"
        message = exceptions[key]["message"]
        assert set(re.findall(r"{(\w+)}", message)) == placeholders, (
            f"{lang}: {key} placeholders"
        )
