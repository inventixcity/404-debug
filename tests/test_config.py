"""
Tests for config.py — file I/O, permission enforcement, and provider catalogue.
"""
import stat
import sys

import pytest

from debug404 import config as cfg

SAMPLE_CONFIG = {
    "provider": "groq",
    "model":    "groq/llama-3.3-70b-versatile",
    "api_key":  "gsk_test_key_1234",
    "mode":     "concept",
}


class TestSaveLoad:
    def test_round_trip(self, tmp_config_dir):
        cfg.save_config(SAMPLE_CONFIG)
        assert cfg.load_config() == SAMPLE_CONFIG

    def test_missing_raises(self, tmp_config_dir):
        with pytest.raises(FileNotFoundError, match="config init"):
            cfg.load_config()

    def test_overwrite(self, tmp_config_dir):
        cfg.save_config(SAMPLE_CONFIG)
        cfg.save_config({**SAMPLE_CONFIG, "mode": "guide"})
        assert cfg.load_config()["mode"] == "guide"

    def test_json_is_indented(self, tmp_config_dir):
        cfg.save_config(SAMPLE_CONFIG)
        raw = (tmp_config_dir / cfg.CONFIG_FILE).read_text(encoding="utf-8")
        assert "\n" in raw


@pytest.mark.skipif(sys.platform == "win32", reason="chmod 600 is Unix-only")
class TestUnixPermissions:
    def test_file_is_600(self, tmp_config_dir):
        cfg.save_config(SAMPLE_CONFIG)
        mode = stat.S_IMODE((tmp_config_dir / cfg.CONFIG_FILE).stat().st_mode)
        assert mode == 0o600, f"Expected 0o600, got {oct(mode)}"


class TestConfigExists:
    def test_false_when_absent(self, tmp_config_dir):
        assert cfg.config_exists() is False

    def test_true_after_save(self, tmp_config_dir):
        cfg.save_config(SAMPLE_CONFIG)
        assert cfg.config_exists() is True


class TestProviderCatalogue:
    def test_five_providers(self):
        assert len(cfg.PROVIDERS) == 5

    def test_all_providers_present(self):
        for key in ("groq", "gemini", "deepseek", "openai", "anthropic"):
            assert key in cfg.PROVIDERS

    def test_required_fields(self):
        required = {"label", "badge", "models", "default_model", "env_var", "key_hint", "cost_note"}
        for key, info in cfg.PROVIDERS.items():
            missing = required - info.keys()
            assert not missing, f"Provider '{key}' missing: {missing}"

    def test_default_model_in_models(self):
        for key, info in cfg.PROVIDERS.items():
            assert info["default_model"] in info["models"].values(), (
                f"Provider '{key}': default_model not in models dict"
            )

    def test_groq_is_first_and_free(self):
        keys = list(cfg.PROVIDERS.keys())
        assert keys[0] == "groq", "Groq should be listed first (recommended free tier)"
        assert "free" in cfg.PROVIDERS["groq"]["cost_note"].lower()
