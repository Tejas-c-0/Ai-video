"""Original-content prompt filter for user ideas, edits, and model outputs.

This is a deterministic local guardrail (not legal advice). It rejects
references to copyrighted characters/franchises and real people, and offers
a clean original rewrite suggestion without silently submitting infringing text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Copyrighted characters, franchises, and recognizable IP terms.
_BLOCKED_IP: tuple[tuple[str, str], ...] = (
    (r"\bnaruto\b", "a young shinobi courier"),
    (r"\bsasuke\b", "a rival storm-blade duelist"),
    (r"\bgoku\b", "an original martial artist"),
    (r"\bvegeta\b", "a proud sky-duelist rival"),
    (r"\bgojo\b", "a blindfolded barrier mage"),
    (r"\bsukuna\b", "a sealed ember spirit"),
    (r"\bluffy\b", "a sky-pirate acrobat"),
    (r"\bzoro\b", "a wandering dual-blade swordfighter"),
    (r"\bichigo\b", "a spirit-warden blade fighter"),
    (r"\btanjiro\b", "a lantern-bearing mountain swordsman"),
    (r"\bnezuko\b", "a silent forest guardian"),
    (r"\beren\b", "a wall-watcher scout"),
    (r"\blevi\b", "a veteran rooftop interceptor"),
    (r"\bpikachu\b", "a small electric fox spirit"),
    (r"\bpokemon\b", "wild elemental creatures"),
    (r"\bpokémon\b", "wild elemental creatures"),
    (r"\bdragon\s*ball\b", "an original high-speed martial duel"),
    (r"\bjujutsu\s*kaisen\b", "an original curse-warding duel"),
    (r"\bdemon\s*slayer\b", "an original blade-vs-spirit duel"),
    (r"\bone\s*piece\b", "an original sea-cliff adventure"),
    (r"\battack\s*on\s*titan\b", "an original giant-wall defense"),
    (r"\bsolo\s*leveling\b", "an original shadow-summoner duel"),
    (r"\bsung\s*jin[\s-]*woo\b", "an original shadow-summoner"),
    (r"\bspider[\s-]*man\b", "a rooftop tether acrobat"),
    (r"\bbatman\b", "a nocturnal cape vigilante"),
    (r"\bsuperman\b", "a hovering sun-knight"),
    (r"\biron\s*man\b", "an armored sky-engineer"),
    (r"\bavengers\b", "an original squad of guardians"),
    (r"\bstar\s*wars\b", "an original star-lane duel"),
    (r"\bdarth\s*vader\b", "an obsidian-armored space general"),
    (r"\bharry\s*potter\b", "an original academy spell-duelist"),
    (r"\bgodzilla\b", "a colossal coastal leviathan"),
    (r"\bmario\b", "an original platform jumper"),
    (r"\bzeld[a]\b", "an original ruin explorer"),
    (r"\bmickey\s*mouse\b", "an original mascot"),
    (r"\bstudio\s*ghibli\b", "hand-painted pastoral cel animation"),
    (r"\bpain\s+vs\b", "a stoic gravity mage versus"),
    (r"\bakatsuki\b", "a crimson-cloak syndicate"),
    (r"\bsharingan\b", "glowing sigil eyes"),
    (r"\bkamehameha\b", "a focused energy wave"),
)

# Real people / public figures and likeness phrasing.
_BLOCKED_REAL_PEOPLE: tuple[tuple[str, str], ...] = (
    (r"\belon\s*musk\b", "a fictional industrialist"),
    (r"\bdonald\s*trump\b", "a fictional city official"),
    (r"\bjoe\s*biden\b", "a fictional elder leader"),
    (r"\bbarack\s*obama\b", "a fictional diplomat"),
    (r"\btaylor\s*swift\b", "a fictional stage singer"),
    (r"\bkeanu\s*reeves\b", "a fictional lone courier"),
    (r"\btom\s*cruise\b", "a fictional stunt pilot"),
    (r"\bscarlett\s*johansson\b", "a fictional field agent"),
    (r"\bdwayne\s*johnson\b", "a fictional heavy brawler"),
    (r"\bthe\s*rock\b", "a fictional heavy brawler"),
    (r"\bcristiano\s*ronaldo\b", "a fictional striker"),
    (r"\blionel\s*messi\b", "a fictional playmaker"),
    (r"\bdrake\b", "a fictional vocalist"),
    (r"\bbeyonc[eé]\b", "a fictional performer"),
    (r"\bhayao\s*miyazaki\b", "warm hand-painted cel animation"),
    (r"\bmakoto\s*shinkai\b", "luminous twilight sky animation"),
    (r"\bface\s+of\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b", "an original character face"),
    (r"\bdeepfake\b", "an original animated performance"),
    (r"\blook\s*alike\s+of\b", "an original character inspired by"),
)

_COMPILED_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    [(re.compile(pat, re.IGNORECASE), repl, "copyrighted_ip") for pat, repl in _BLOCKED_IP]
    + [
        (
            re.compile(pat, 0 if "face\\s+of" in pat else re.IGNORECASE),
            repl,
            "real_person",
        )
        for pat, repl in _BLOCKED_REAL_PEOPLE
    ]
)

_SKIP_KEYS = frozenset({"id", "version", "fps", "seconds", "contact_frame"})


@dataclass(frozen=True)
class SafetyResult:
    ok: bool
    reason: str | None = None
    matches: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    suggested_rewrite: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "reason": self.reason,
            "matches": list(self.matches),
            "categories": list(self.categories),
            "suggested_rewrite": self.suggested_rewrite,
        }


def check_text(text: str) -> SafetyResult:
    """Validate a single text string for original-content safety."""
    if not isinstance(text, str) or not text.strip():
        return SafetyResult(ok=True)
    matched: list[str] = []
    categories: list[str] = []
    rewritten = text
    for pattern, replacement, category in _COMPILED_RULES:
        found = pattern.findall(text)
        if found:
            for item in found:
                token = item if isinstance(item, str) else " ".join(item)
                if token.lower() not in {m.lower() for m in matched}:
                    matched.append(token)
            if category not in categories:
                categories.append(category)
            rewritten = pattern.sub(replacement, rewritten)
    if not matched:
        return SafetyResult(ok=True)
    cat_label = " and ".join(
        "copyrighted characters/IP" if c == "copyrighted_ip" else "real people/likenesses"
        for c in categories
    )
    return SafetyResult(
        ok=False,
        reason=f"ASTRA generates original content only. Detected {cat_label}: {', '.join(matched)}.",
        matches=tuple(matched),
        categories=tuple(categories),
        suggested_rewrite=rewritten.strip(),
    )


def _iter_strings(obj: Any, path: str = "$") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(obj, str):
        found.append((path, obj))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            found.extend(_iter_strings(item, f"{path}[{idx}]"))
    elif isinstance(obj, dict):
        for key, value in obj.items():
            if key in _SKIP_KEYS:
                continue
            found.extend(_iter_strings(value, f"{path}.{key}"))
    return found


def check_mapping(payload: dict[str, Any], label: str = "content") -> SafetyResult:
    """Recursively scan all string fields in a dict (tolerant of future v2 fields)."""
    all_matches: list[str] = []
    all_categories: list[str] = []
    flagged_paths: list[str] = []
    for path, value in _iter_strings(payload):
        res = check_text(value)
        if not res.ok:
            flagged_paths.append(path)
            for m in res.matches:
                if m.lower() not in {x.lower() for x in all_matches}:
                    all_matches.append(m)
            for c in res.categories:
                if c not in all_categories:
                    all_categories.append(c)
    if not flagged_paths:
        return SafetyResult(ok=True)
    cat_label = " and ".join(
        "copyrighted characters/IP" if c == "copyrighted_ip" else "real people/likenesses"
        for c in all_categories
    )
    return SafetyResult(
        ok=False,
        reason=(
            f"Safety filter blocked {label} ({', '.join(flagged_paths)}). "
            f"Detected {cat_label}: {', '.join(all_matches)}."
        ),
        matches=tuple(all_matches),
        categories=tuple(all_categories),
        suggested_rewrite=None,
    )


def check_board(board: dict[str, Any]) -> SafetyResult:
    """Run safety checks over an entire storyboard (v1 and extra v2 fields)."""
    return check_mapping(board, label="storyboard output")


def check_shot_fields(fields: dict[str, Any]) -> SafetyResult:
    """Run safety checks over edited shot fields or regenerate overrides."""
    return check_mapping(fields, label="shot edit")
