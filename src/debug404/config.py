"""
Cross-platform configuration management for 404-debug.

Storage location (resolved by platformdirs, never hard-coded):
  Linux   :  ~/.config/404-debug/config.json
  macOS   :  ~/Library/Application Support/404-debug/config.json
  Windows :  %APPDATA%\\404-debug\\config.json

Schema:
  {
    "provider": str,      one of the PROVIDERS keys
    "model":    str,      litellm model string
    "api_key":  str,      raw API key
    "mode":     str,      "concept" | "guide"
    "deep":     bool      auto-enable deep mode (project graph context)
  }

Cost guidance (as of May 2025)
════════════════════════════════
Provider   │ Recommended Model         │ Input $/1M │ Output $/1M │ Free Tier
───────────┼───────────────────────────┼────────────┼─────────────┼──────────
Groq       │ llama-3.3-70b-versatile   │  FREE       │  FREE       │ ✔ Generous
Gemini     │ gemini-2.5-flash          │ $0.15       │  $0.60      │ ✔ Limited
DeepSeek   │ deepseek/deepseek-chat    │ $0.14       │  $0.28      │ ✘ Paid
OpenAI     │ gpt-4o-mini               │ $0.15       │  $0.60      │ ✘ Paid
Anthropic  │ claude-3-haiku-20240307   │ $0.25       │  $1.25      │ ✘ Paid

Recommendation for students: start with Groq (free) or Gemini (free-tier).
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from platformdirs import user_config_dir

APP_NAME   = "404-debug"
CONFIG_FILE = "config.json"

# ── Provider / Model catalogue ────────────────────────────────────────────────

PROVIDERS: dict[str, dict] = {
    "groq": {
        "label": "Groq  ★ RECOMMENDED FOR STUDENTS — generous free tier",
        "badge": "[bold green]FREE[/bold green]",
        "models": {
            "llama-3.3-70b  (best quality, free)": "groq/llama-3.3-70b-versatile",
            "llama-3.1-8b   (fastest, free)":      "groq/llama-3.1-8b-instant",
            "mixtral-8x7b   (balanced, free)":     "groq/mixtral-8x7b-32768",
        },
        "default_model": "groq/llama-3.3-70b-versatile",
        "env_var":  "GROQ_API_KEY",
        "key_hint": "Free key (no card needed) → https://console.groq.com/keys",
        "cost_note": "Completely free with generous rate limits",
    },
    "gemini": {
        "label": "Google Gemini  — free tier + cheap paid",
        "badge": "[bold cyan]FREE TIER[/bold cyan]",
        "models": {
            "gemini-2.5-flash      (best for students, free-tier)": "gemini/gemini-2.5-flash",
            "gemini-2.5-flash-lite (ultra-cheap, $0.10/1M input)":  "gemini/gemini-2.5-flash-lite",
            "gemini-2.5-pro        (highest quality, $1.25/1M)":    "gemini/gemini-2.5-pro",
        },
        "default_model": "gemini/gemini-2.5-flash",
        "env_var":  "GEMINI_API_KEY",
        "key_hint": "Free key → https://aistudio.google.com/app/apikey",
        "cost_note": "$0.15/1M input after free tier",
    },
    "deepseek": {
        "label": "DeepSeek  — cheapest paid option, exceptional coding quality",
        "badge": "[bold yellow]$0.14/1M[/bold yellow]",
        "models": {
            "deepseek-chat  (V3, best quality, $0.14/1M input)": "deepseek/deepseek-chat",
            "deepseek-coder (optimised for code, $0.14/1M)":     "deepseek/deepseek-coder",
        },
        "default_model": "deepseek/deepseek-chat",
        "env_var":  "DEEPSEEK_API_KEY",
        "key_hint": "Key → https://platform.deepseek.com/api_keys",
        "cost_note": "$0.14/1M input — extremely affordable",
    },
    "openai": {
        "label": "OpenAI",
        "badge": "[yellow]$0.15/1M[/yellow]",
        "models": {
            "gpt-4o-mini  (affordable, strong reasoning)": "openai/gpt-4o-mini",
            "gpt-4o       (best quality)":                 "openai/gpt-4o",
        },
        "default_model": "openai/gpt-4o-mini",
        "env_var":  "OPENAI_API_KEY",
        "key_hint": "Key → https://platform.openai.com/api-keys",
        "cost_note": "$0.15/1M input",
    },
    "anthropic": {
        "label": "Anthropic (Claude)",
        "badge": "[yellow]$0.25/1M[/yellow]",
        "models": {
            "claude-3-haiku   (cheapest, fast)":   "anthropic/claude-3-haiku-20240307",
            "claude-3-5-sonnet (balanced quality)": "anthropic/claude-3-5-sonnet-20241022",
        },
        "default_model": "anthropic/claude-3-haiku-20240307",
        "env_var":  "ANTHROPIC_API_KEY",
        "key_hint": "Key → https://console.anthropic.com/settings/keys",
        "cost_note": "$0.25/1M input",
    },
}


# ── Path helpers ──────────────────────────────────────────────────────────────

def _config_dir() -> Path:
    path = Path(user_config_dir(APP_NAME, appauthor=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _config_path() -> Path:
    return _config_dir() / CONFIG_FILE


# ── Public API ────────────────────────────────────────────────────────────────

def config_exists() -> bool:
    return _config_path().exists()


def load_config() -> dict:
    """
    Load and return the configuration dictionary.

    Raises FileNotFoundError when the config has not been initialised.
    """
    path = _config_path()
    if not path.exists():
        raise FileNotFoundError(
            "No configuration found. Run `404 config init` to get started."
        )
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_config(data: dict) -> None:
    """
    Persist the config dict to disk and restrict permissions on Unix (0o600).
    """
    path = _config_path()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    if os.name != "nt":
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def get_config_path() -> Path:
    return _config_path()
