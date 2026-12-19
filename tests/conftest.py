"""Fixtures for the Hangman plugin tests.

These run against FiestaBoard's real ``src`` package (PluginBase, the trigger
service and the text-to-board renderer), so run them from a FiestaBoard
checkout or container, with this plugin in ``plugins/vestaboard_hangman`` or anywhere
else -- the module is loaded straight from its file.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

PLUGIN_DIR = Path(__file__).parent.parent
_MODULE_NAME = "hangman_plugin_under_test"

_spec = importlib.util.spec_from_file_location(_MODULE_NAME, PLUGIN_DIR / "__init__.py")
hangman_module = importlib.util.module_from_spec(_spec)
sys.modules[_MODULE_NAME] = hangman_module
_spec.loader.exec_module(hangman_module)


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Each test gets its own FiestaBoard data dir, so saved games never leak."""
    monkeypatch.setenv("FIESTABOARD_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def fresh_trigger_service():
    from src.triggers.service import reset_trigger_service

    reset_trigger_service()
    yield
    reset_trigger_service()


@pytest.fixture
def mod():
    return hangman_module


@pytest.fixture
def manifest():
    import json

    with open(PLUGIN_DIR / "manifest.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def plugin(mod, manifest):
    p = mod.HangmanPlugin(manifest)
    p.config = {"lives": 10, "board_minutes": 480, "custom_words": ""}
    return p


@pytest.fixture
def game(plugin):
    """A plugin with a known word in play: 'Açores' -> ACORES."""
    plugin.config = {**plugin.config, "custom_words": "Ilhas: Açores"}
    plugin.receive_payload({"action": "new_game", "category": "custom_ilhas"}, {})
    return plugin
