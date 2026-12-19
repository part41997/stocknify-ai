"""Deterministic classifiers used when labelling collected text.

These labels are local heuristics. They are not verified facts.
"""

from app.research.text import normalize_text

POSITIVE_TERMS = {
    "profit",
    "growth",
    "upgrade",
    "beat",
    "record",
    "surge",
    "rally",
    "expansion",
    "wins",
    "approval",
    "dividend",
    "buyback",
    "outperform",
    "strong",
}
NEGATIVE_TERMS = {
    "loss",
    "fraud",
    "probe",
    "downgrade",
    "decline",
    "fall",
    "penalty",
    "default",
    "lawsuit",
    "scam",
    "raid",
    "weak",
    "cut",
    "miss",
    "ban",
}
RUMOUR_TERMS = {
    "rumour",
    "rumor",
    "reportedly",
    "sources say",
    "unverified",
    "speculation",
    "speculated",
    "may acquire",
    "in talks",
    "whisper",
    "allegedly",
}
EVENT_PATTERNS = {
    "earnings": ("quarterly results", "q1", "q2", "q3", "q4", "earnings", "net profit", "revenue"),
    "m_and_a": ("acquire", "acquisition", "merger", "takeover", "stake sale"),
    "capital_return": ("dividend", "buyback", "bonus issue"),
    "management": ("ceo", "cfo", "resign", "appoint", "management"),
    "regulatory": ("sebi", "rbi", "penalty", "probe", "regulator", "compliance"),
    "legal": ("lawsuit", "court", "litigation", "fraud"),
    "rating": ("upgrade", "downgrade", "rating"),
}
PROMOTIONAL_TERMS = {
    "buy now",
    "multibagger",
    "guaranteed return",
    "sure shot",
    "jackpot",
    "whatsapp",
    "telegram",
    "dm me",
    "paid group",
    "target 100%",
}


def classify_sentiment(text: str) -> tuple[str, float]:
    tokens = set(normalize_text(text).split())
    positive = len(tokens & POSITIVE_TERMS)
    negative = len(tokens & NEGATIVE_TERMS)
    if positive == 0 and negative == 0:
        return "neutral", 0.45
    if positive > negative:
        return "positive", min(0.9, 0.55 + 0.1 * (positive - negative))
    if negative > positive:
        return "negative", min(0.9, 0.55 + 0.1 * (negative - positive))
    return "neutral", 0.5


def is_rumour(text: str) -> bool:
    lowered = normalize_text(text)
    return any(term in lowered for term in RUMOUR_TERMS)


def detect_events(text: str) -> list[str]:
    lowered = normalize_text(text)
    events = [name for name, patterns in EVENT_PATTERNS.items() if any(pattern in lowered for pattern in patterns)]
    return events


def is_promotional(text: str) -> bool:
    lowered = normalize_text(text)
    return any(term in lowered for term in PROMOTIONAL_TERMS)
