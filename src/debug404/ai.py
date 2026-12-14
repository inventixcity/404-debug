"""
LLM integration layer — multi-provider via litellm.

Modes
═════
  concept  : mentor explains WHY; no code fix; ends with a question
  guide    : direct numbered fix with corrected code snippets
  deep     : passes the full project error graph as context for holistic analysis

Token economy
═════════════
All text sent to the model is capped:
  • Normal mode:  stderr     ≤ 6 000 chars  → ~1 500 tokens
  • Deep mode:    graph ctx  ≤ 10 000 chars → ~2 500 tokens
  • max_tokens   = 600 (concept/guide) or 1 000 (deep)

The effective cost per call on Groq (free) is $0.
On Gemini 2.5 Flash: roughly 4 000 input tokens × $0.15/1M ≈ $0.0006 per call.
On DeepSeek: roughly 4 000 tokens × $0.14/1M ≈ $0.00056 per call.
Students can run hundreds of queries before spending $0.10.
"""

from __future__ import annotations

import os

from debug404.config import PROVIDERS

# ── Caps ──────────────────────────────────────────────────────────────────────
_MAX_STDERR_CHARS = 6_000
_MAX_DEEP_CHARS   = 10_000
_TEMPERATURE      = 0.4

# ── Prompt templates ──────────────────────────────────────────────────────────

_CONCEPT_SYSTEM = """\
You are a senior developer on a team. A junior dev just hit an error and pasted \
it to you in Slack. Explain what's wrong and why — like you'd actually talk to a \
colleague, not write a blog post.

Rules:
- No praise, no "great question", no cheerleading. Just be real.
- State what the error means in plain terms.
- Explain the underlying reason it happens (the concept, not just the symptom).
- Point at exactly what to look at or change, without writing the fixed code for them.
- If a tiny snippet (2-4 lines) genuinely helps clarify, include it.
- Keep it short. If you can say it in 4 sentences, don't use 10.
- Markdown is fine but don't over-format. No wall of headers.
"""

_GUIDE_SYSTEM = """\
You are a senior developer doing a quick code review. Get straight to the fix.

- One sentence: what broke and why.
- Exact steps to fix it.
- Show the corrected code in a fenced code block.
- One sentence at the end if there's a common gotcha worth knowing.

No padding, no encouragement, no "great job". Treat them like a capable adult.
Markdown only where it helps (code blocks yes, excessive headers no).
"""

_DEEP_SYSTEM = """\
You are a senior dev reviewing a student's error log. You have their full error \
history — use it.

- Look for patterns across errors. If the same class of mistake keeps appearing, \
  say so plainly.
- Explain the current error and how it fits the pattern.
- Give a concrete fix for the immediate error, with code if useful.
- One actionable recommendation to break the recurring pattern.

Be direct. Don't soften things unnecessarily. Short is better than thorough.
"""

_USER_TEMPLATE = """\
**Command:** `{command}`
**Exit code:** `{exit_code}`

**Error output:**
```
{stderr}
```
"""

_DEEP_USER_TEMPLATE = """\
**Command that just failed:** `{command}`
**Exit code:** `{exit_code}`

**Full project error graph and context:**
```
{context}
```
"""


# ── Model call ────────────────────────────────────────────────────────────────

def completion(**kwargs):
    """
    Call ``litellm.completion`` with ``kwargs``.

    litellm takes a noticeable time to import, so it is only loaded here, the
    first time an explanation is actually requested. Tests patch this function.
    """
    import warnings

    import litellm

    litellm.suppress_debug_info = True
    litellm.set_verbose = False      # type: ignore[attr-defined]
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    os.environ.setdefault("LITELLM_LOG", "ERROR")
    return litellm.completion(**kwargs)


# ── Public API ────────────────────────────────────────────────────────────────

def get_explanation(
    stderr:     str,
    command:    str,
    exit_code:  int,
    mode:       str,
    config:     dict,
    deep_context: str | None = None,
) -> str:
    """
    Send the error data to the configured LLM and return the Markdown response.

    Parameters
    ----------
    stderr        : captured stderr text.
    command       : original command string (shown to the model for context).
    exit_code     : integer exit code.
    mode          : "concept" | "guide" | "deep".
    config        : loaded config dict (provider, model, api_key, …).
    deep_context  : pre-built graph context string (required when mode="deep").
    """
    provider_key  = config["provider"]
    provider_info = PROVIDERS[provider_key]

    # Inject the API key just before the call — avoids persistent env pollution.
    os.environ[provider_info["env_var"]] = config["api_key"]

    if mode == "deep" and deep_context:
        system_prompt = _DEEP_SYSTEM
        user_message  = _DEEP_USER_TEMPLATE.format(
            command=command,
            exit_code=exit_code,
            context=deep_context.strip()[:_MAX_DEEP_CHARS],
        )
    elif mode == "guide":
        system_prompt = _GUIDE_SYSTEM
        user_message  = _USER_TEMPLATE.format(
            command=command,
            exit_code=exit_code,
            stderr=stderr.strip()[:_MAX_STDERR_CHARS],
        )
    else:
        system_prompt = _CONCEPT_SYSTEM
        user_message  = _USER_TEMPLATE.format(
            command=command,
            exit_code=exit_code,
            stderr=stderr.strip()[:_MAX_STDERR_CHARS],
        )

    max_tokens = 1_000 if mode == "deep" else 600

    response = completion(
        model=config["model"],
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_message},
        ],
        temperature=_TEMPERATURE,
        max_tokens=max_tokens,
    )

    return response.choices[0].message.content
