"""Source credibility / state-affiliation profiles for news publishers.

The *concept* is borrowed from worldmonitor's ``SOURCE_PROPAGANDA_RISK`` table,
but every entry here is re-derived from public facts about each outlet — no
third-party (AGPL) code or data file is copied.

The lookup is keyed by the ``publisher`` field stored on each article. Only
outlets that carry a meaningful credibility signal (state-affiliated or known
high-risk) are listed; wire services and ordinary outlets resolve to ``None``
so the dashboard shows no badge and ``news.json`` stays lean.
"""

from __future__ import annotations

# risk ∈ {"medium", "high"} — anything worth surfacing on a news card.
SOURCE_RISK_PROFILES: dict[str, dict[str, str]] = {}


def _register(profile: dict[str, str], *names: str) -> None:
    """Map every alias in *names* (e.g. English + native script) to one profile."""
    for name in names:
        SOURCE_RISK_PROFILES[name] = profile


# ── High: state-controlled media ──
_register({"risk": "high", "state_affiliated": "China", "note": "中國官方通訊社"}, "Xinhua", "新華社")
_register({"risk": "high", "state_affiliated": "China", "note": "中國國營廣播"}, "CGTN")
_register({"risk": "high", "state_affiliated": "China", "note": "中共黨媒"}, "Global Times", "環球時報")
_register({"risk": "high", "state_affiliated": "China", "note": "中共中央機關報"}, "People's Daily", "人民日報")
_register({"risk": "high", "state_affiliated": "Russia", "note": "俄羅斯國營通訊社"}, "TASS")
_register({"risk": "high", "state_affiliated": "Russia", "note": "俄羅斯國營媒體，歐盟禁播"}, "RT")
_register({"risk": "high", "state_affiliated": "Russia", "note": "俄羅斯國營媒體"}, "Sputnik")

# ── Medium: state-affiliated ownership / known lean ──
_register(
    {"risk": "medium", "state_affiliated": "China", "note": "阿里巴巴持有，涉中議題偏北京"},
    "South China Morning Post",
)


def resolve_source_risk(publisher: str | None) -> dict[str, str] | None:
    """Return the risk profile for ``publisher``, or ``None`` if unrated."""
    if not publisher:
        return None
    return SOURCE_RISK_PROFILES.get(publisher.strip())
