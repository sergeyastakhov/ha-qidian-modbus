"""User-facing texts stay in step across the source and shipped languages."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "qidian_modbus"
SHIPPED = ("translations/en.json", "translations/ru.json")
PLACEHOLDER = re.compile(r"{(\w+)}")


def _load(name: str) -> dict[str, Any]:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


def _flatten(node: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, path))
        else:
            flat[path] = value
    return flat


def test_translation_keys_match() -> None:
    """Every shipped language carries the keys of the source strings."""
    reference = _flatten(_load("strings.json"))
    for name in SHIPPED:
        assert set(_flatten(_load(name))) == set(reference), name


def test_translation_placeholders_match() -> None:
    """A placeholder added to one file must exist in every file."""
    reference = _flatten(_load("strings.json"))
    for name in SHIPPED:
        shipped = _flatten(_load(name))
        mismatched = [
            key
            for key, text in reference.items()
            if isinstance(text, str)
            and isinstance(shipped[key], str)
            and set(PLACEHOLDER.findall(text)) != set(PLACEHOLDER.findall(shipped[key]))
        ]
        assert not mismatched, f"{name}: placeholders differ in {mismatched}"


def test_icons_cover_all_entity_names() -> None:
    """Each entity translation key has an MDI icon."""
    strings = _load("strings.json")
    icons = _load("icons.json")["entity"]
    for platform, names in strings["entity"].items():
        assert set(icons[platform]) == set(names), platform


@pytest.mark.parametrize("name", ["strings.json", *SHIPPED])
def test_save_and_no_reset_wording(name: str) -> None:
    """The published wording describes Save only and never offers a reset."""
    payload = _load(name)
    assert "save_settings" in payload["entity"]["button"]
    assert "zero_offset" in payload["entity"]["number"]
    text = json.dumps(payload, ensure_ascii=False).lower()
    assert "reset" not in text
    assert "сброс" not in text  # noqa: RUF001 - the word is deliberately Russian
