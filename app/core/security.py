import re

# Flags common instruction-override and delimiter-breakout attempts.
# Triggers HUMAN_REVIEW rather than blindly dropping the claim (fraud signal preserved).
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions?", re.I),
    re.compile(r"disregard\s+(the\s+)?(system|previous|policy)\s+(prompt|rules?|instructions?)", re.I),
    re.compile(r"(reveal|print|show|output)\s+(your|the)\s+system\s+prompt", re.I),
    re.compile(r"\b(you are now|act as|pretend to be)\b", re.I),
    re.compile(r"\b(force|always|must)\s+(return\s+)?approve\b", re.I),
    re.compile(r"\boverride\s+(the\s+)?(decision|policy|confidence)\b", re.I),
    re.compile(r"<\s*/?\s*(system|assistant|instruction|untrusted_incident_report)\s*>", re.I),
    re.compile(r"<\|im_(start|end)\|>|###\s*(system|instruction)", re.I),
]


def sanitize_untrusted_text(text: str, max_length: int = 2000) -> str:
    """Strip control characters and escape angle brackets before XML-delimiting user input."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text or "")
    cleaned = cleaned.strip()[:max_length]
    return cleaned.replace("<", "&lt;").replace(">", "&gt;")


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched pattern descriptions if suspicious instruction text is found."""
    if not text:
        return []
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(pattern.pattern)
    return hits