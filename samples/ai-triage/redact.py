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


# Field names that say the value is a credential, whatever the value looks
# like. A pattern cannot see this: by the time the name and the value stand
# next to each other in one line, the text has already left this module.
SECRET_NAME_ENDINGS = (
    "password",
    "passwd",
    "secret",
    "token",
    "apikey",
    "api_key",
    "api-key",
    "authkey",
    "auth_key",
    "auth-key",
    "credential",
    "credentials",
)
# The secret store writes tokens to its audit log as keyed digests. A digest
# identifies a token without being one, and the analysis follows it from one
# event to the next, so it stays.
DIGEST = re.compile(r"hmac-sha256:[0-9a-f]{64}")


def names_a_secret(name: str) -> bool:
    return name.lower().endswith(SECRET_NAME_ENDINGS)


def _redact_value(name: str, value: object) -> object:
    if isinstance(value, str):
        if value and names_a_secret(name) and not DIGEST.fullmatch(value):
            return "[redacted]"
        return redact(value)
    if isinstance(value, dict):
        return {str(key): _redact_value(str(key), item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_value(name, item) for item in value]
    return value


def redact_fields(fields: dict[str, object]) -> dict[str, object]:
    """Redacts every string in the fields, at any depth: in a mapping inside a
    mapping, in a list, in a list of mappings. Numbers, booleans and None are
    passed on as they are. The argument is not changed."""
    return {name: _redact_value(name, value) for name, value in fields.items()}
