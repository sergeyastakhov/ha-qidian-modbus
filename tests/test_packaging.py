"""Manifest, version, stack and repository metadata stay in step."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from homeassistant.const import __version__ as installed_homeassistant
from PIL import Image

from custom_components.qidian_modbus.const import DOMAIN

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / DOMAIN


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_and_package_version_are_one_version() -> None:
    """The manifest, package metadata and HACS setup describe the same 0.1.0."""
    manifest = _json(COMPONENT / "manifest.json")
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == "Qidian Modbus"
    assert manifest["config_flow"] is True
    assert manifest["dependencies"] == ["modbus"]
    assert manifest["connectivity"] == ["modbus"]
    assert manifest["integration_type"] == "device"
    assert manifest["iot_class"] == "local_polling"
    assert manifest["categories"] == ["sensors"]
    assert manifest["requirements"] == ["qidian-modbus-library==0.1.0"]
    assert manifest["version"] == "0.1.0"
    assert manifest["quality_scale"] == "bronze"
    assert manifest["issue_tracker"] == (
        "https://github.com/sergeyastakhov/ha-qidian-modbus/issues"
    )
    assert "qidian_modbus_library" in manifest["loggers"]
    assert "modbus_connection" in manifest["loggers"]
    assert "tmodbus" in manifest["loggers"]

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.1.0"' in pyproject


def test_hacs_minimum_is_the_tested_home_assistant_version() -> None:
    """The minimum Home Assistant version is the installed test harness."""
    hacs = _json(ROOT / "hacs.json")
    assert hacs["name"] == "Qidian Modbus"
    assert hacs["homeassistant"] == installed_homeassistant


def test_requirements_pin_the_protocol_library() -> None:
    """The test stack and manifest name the exact published library version."""
    requirements = (ROOT / "requirements_test.txt").read_text(encoding="utf-8")
    assert "qidian-modbus-library==0.1.0" in requirements
    assert "pytest-homeassistant-custom-component==0.13.375" in requirements


def test_quality_scale_has_a_status_for_every_rule() -> None:
    """Every listed quality-scale rule is done, todo or explicitly exempt."""
    quality = (COMPONENT / "quality_scale.yaml").read_text(encoding="utf-8")
    statuses = [
        line.strip().split(": ", 1)[1]
        for line in quality.splitlines()
        if line.strip().startswith("status: ")
    ]
    assert statuses
    assert set(statuses) <= {"done", "todo", "exempt"}
    assert "bronze" in (COMPONENT / "manifest.json").read_text(encoding="utf-8")


def test_brand_images_have_required_sides() -> None:
    """Brand icons and logos ship inside the component at the documented sizes."""
    expected = {
        "icon.png": (256, 256),
        "icon@2x.png": (512, 512),
        "logo.png": (320, 128),
        "logo@2x.png": (640, 256),
    }
    for name, size in expected.items():
        with Image.open(COMPONENT / "brand" / name) as image:
            assert image.size == size, name


def test_docs_and_live_check_exist() -> None:
    """Both README languages and the live-check checklist are present."""
    for name in ("README.md", "README.ru.md", "docs/live-check.md", "docs/brand-assets.md"):
        assert (ROOT / name).is_file(), name
