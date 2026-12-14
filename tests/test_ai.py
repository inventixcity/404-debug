"""
Tests for ai.py — LLM integration.
litellm.completion is mocked throughout to avoid real API calls in CI.
"""
from unittest.mock import MagicMock, patch

import pytest

from debug404.ai import _MAX_DEEP_CHARS, _MAX_STDERR_CHARS, _TEMPERATURE, get_explanation

MOCK_CONFIG = {
    "provider": "groq",
    "model":    "groq/llama-3.3-70b-versatile",
    "api_key":  "test-key-abc",
    "mode":     "concept",
}


def _mock_resp(text: str) -> MagicMock:
    m = MagicMock()
    m.choices[0].message.content = text
    return m


class TestReturnType:
    def test_concept_returns_str(self):
        with patch("debug404.ai.completion", return_value=_mock_resp("Because…")):
            r = get_explanation("NameError", "python s.py", 1, "concept", MOCK_CONFIG)
        assert isinstance(r, str)

    def test_guide_returns_str(self):
        with patch("debug404.ai.completion", return_value=_mock_resp("Step 1:")):
            r = get_explanation("SyntaxError", "python s.py", 1, "guide", MOCK_CONFIG)
        assert isinstance(r, str)

    def test_deep_returns_str(self):
        ctx = "=== PROJECT === nodes: [] edges: []"
        with patch("debug404.ai.completion", return_value=_mock_resp("Pattern found:")):
            r = get_explanation("err", "python s.py", 1, "deep", MOCK_CONFIG,
                                deep_context=ctx)
        assert isinstance(r, str)


class TestPromptConstruction:
    def _call_kwargs(self, mode, deep_context=None):
        captured = []
        def fake(**kw):
            captured.append(kw)
            return _mock_resp("ok")
        with patch("debug404.ai.completion", side_effect=fake):
            get_explanation("err", "g++ main.cpp", 1, mode, MOCK_CONFIG,
                            deep_context=deep_context)
        return captured[0]

    def test_concept_system_prompt_mentions_mentor(self):
        kw = self._call_kwargs("concept")
        sys_msg = kw["messages"][0]["content"]
        assert "mentor" in sys_msg.lower() or "why" in sys_msg.lower()

    def test_guide_system_prompt_mentions_fix(self):
        kw = self._call_kwargs("guide")
        sys_msg = kw["messages"][0]["content"]
        assert "fix" in sys_msg.lower() or "step" in sys_msg.lower()

    def test_deep_system_prompt_mentions_patterns(self):
        kw = self._call_kwargs("deep", deep_context="PROJECT_CONTEXT_HERE")
        sys_msg = kw["messages"][0]["content"]
        assert "pattern" in sys_msg.lower() or "history" in sys_msg.lower()

    def test_command_in_user_message(self):
        kw = self._call_kwargs("concept")
        assert "g++ main.cpp" in kw["messages"][1]["content"]

    def test_model_string_forwarded(self):
        kw = self._call_kwargs("concept")
        assert kw["model"] == "groq/llama-3.3-70b-versatile"

    def test_deep_context_in_user_message(self):
        kw = self._call_kwargs("deep", deep_context="UNIQUE_GRAPH_STRING_XYZ")
        assert "UNIQUE_GRAPH_STRING_XYZ" in kw["messages"][1]["content"]


class TestTruncation:
    def _stderr_in_user_msg(self, stderr, mode="concept"):
        captured = []
        def fake(**kw):
            captured.append(kw)
            return _mock_resp("ok")
        with patch("debug404.ai.completion", side_effect=fake):
            get_explanation(stderr, "python s.py", 1, mode, MOCK_CONFIG)
        return captured[0]["messages"][1]["content"]

    def test_long_stderr_capped(self):
        long = "E" * (_MAX_STDERR_CHARS * 2)
        msg = self._stderr_in_user_msg(long)
        assert msg.count("E") <= _MAX_STDERR_CHARS + 200

    def test_short_stderr_not_truncated(self):
        short = "NameError: x is not defined"
        msg = self._stderr_in_user_msg(short)
        assert short in msg

    def test_deep_context_capped(self):
        ctx = "X" * (_MAX_DEEP_CHARS * 2)
        captured = []
        def fake(**kw):
            captured.append(kw)
            return _mock_resp("ok")
        with patch("debug404.ai.completion", side_effect=fake):
            get_explanation("", "cmd", 1, "deep", MOCK_CONFIG, deep_context=ctx)
        msg = captured[0]["messages"][1]["content"]
        assert msg.count("X") <= _MAX_DEEP_CHARS + 200


class TestApiKeyInjection:
    def test_groq_key_injected(self, monkeypatch):
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        with patch("debug404.ai.completion", return_value=_mock_resp("ok")):
            import os
            get_explanation("err", "cmd", 1, "concept", MOCK_CONFIG)
            assert os.environ.get("GROQ_API_KEY") == "test-key-abc"

    def test_temperature_is_low(self):
        captured = []
        def fake(**kw):
            captured.append(kw)
            return _mock_resp("ok")
        with patch("debug404.ai.completion", side_effect=fake):
            get_explanation("err", "cmd", 1, "concept", MOCK_CONFIG)
        assert captured[0]["temperature"] == _TEMPERATURE
        assert _TEMPERATURE <= 0.5


class TestLazyImport:
    def test_completion_forwards_to_litellm(self):
        import sys
        fake = MagicMock()
        fake.completion.return_value = _mock_resp("from litellm")
        with patch.dict(sys.modules, {"litellm": fake}):
            r = get_explanation("err", "cmd", 1, "concept", MOCK_CONFIG)
        assert r == "from litellm"
        assert fake.completion.call_args.kwargs["model"] == MOCK_CONFIG["model"]
        assert fake.suppress_debug_info is True
