"""Best-effort secret removal before text is stored."""

import re

KEYED = re.compile(
    r"""(?i)(bearer\s+|authorization["']?\s*[=:]\s*["']?basic\s+|"""
    r"""(?:api[_-]?key|token|password|passwd|secret)["']?\s*[=:]\s*["']?)[^\s,;"'}]+"""
)
BARE = re.compile(r"\b(sk-|hf_|ghp_|github_pat_)[A-Za-z0-9_-]{8,}")


def redact(text: str) -> str:
    return BARE.sub(r"\1[redacted]", KEYED.sub(r"\1[redacted]", text))[:2000]
