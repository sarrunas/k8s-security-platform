"""Takes credentials out of text before it leaves the cluster.

Log lines and command lines can carry tokens. What is sent to the language
model is first passed through here; the stored alert keeps the original.
The patterns are narrow on purpose: digests, addresses and names are what
the analysis needs and are left alone.
"""

from __future__ import annotations

import re

# (kind, what to find, what to put there)
PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "private-key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
        "[redacted:private-key]",
    ),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]*)?"), "[redacted:jwt]"),
    ("gitlab-token", re.compile(r"\bgl(?:pat|dt|rt|cbt|ptt|ft|soat)-[A-Za-z0-9_.-]{16,}"), "[redacted:gitlab-token]"),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"), "[redacted:github-token]"),
    ("tailscale-key", re.compile(r"\btskey-[A-Za-z0-9-]{16,}"), "[redacted:tailscale-key]"),
    ("vault-token", re.compile(r"\b(?:hv[sbr]|[sb])\.[A-Za-z0-9_-]{20,}"), "[redacted:vault-token]"),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "[redacted:api-key]"),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[redacted:aws-key]"),
    ("authorization", re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{16,}"), r"\1 [redacted]"),
    ("url-password", re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^\s:/@]+):[^\s@/]+@"), r"\1:[redacted]@"),
    (
        "assigned-secret",
        re.compile(r"""(?i)\b((?:pass(?:word|wd)?|secret|token|api[_-]?key|authkey|credential)s?["']?\s*[=:]\s*["']?)[^\s"',;&]{6,}"""),
        r"\1[redacted]",
    ),
    (
        "flag-secret",
        re.compile(r"(?i)(--?(?:pass(?:word)?|token|secret|api-key|auth-?key)[ =])[^\s-][^\s]{5,}"),
        r"\1[redacted]",
    ),
)


def redact(text: str) -> str:
    for _, pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_fields(fields: dict[str, object]) -> dict[str, object]:
    return {name: redact(value) if isinstance(value, str) else value for name, value in fields.items()}
