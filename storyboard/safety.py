"""Offline screening of known names. An empty match set cannot certify originality."""
import re
import unicodedata

# Keep ambiguous common words out of the single-name list.
_NAMES = (
    "naruto", "itachi", "madara", "pain from naruto", "one punch man", "saitama", "sasuke", "kakashi", "goku", "vegeta", "luffy", "sung jinwoo",
    "sung jin woo", "solo leveling", "dragon ball", "dragonball", "one piece anime",
    "one piece characters", "from one piece", "jujutsu kaisen", "gojo", "demon slayer",
    "attack on titan", "pokemon", "pikachu", "batman", "spider man", "spiderman",
    "harry potter", "avengers", "marvel cinematic universe", "captain america", "mickey mouse", "star wars", "iron man", "marvel studios", "superman",
    "taylor swift", "dwayne johnson", "barack obama", "narendra modi", "albert einstein", "elon musk", "keanu reeves", "virat kohli", "tom cruise",
    "shah rukh khan", "donald trump", "cristiano ronaldo", "lionel messi",
    "ナルト", "悟空",
)


def _normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cf", "Mn"))
    return re.sub(r"[\W_]+", " ", text).strip()


_PATTERN = re.compile(r"\b(?:" + "|".join(map(re.escape, _NAMES)) + r")\b")


def check_text(text: str) -> None:
    """Raise ValueError for a known match, otherwise return None."""
    if not isinstance(text, str) or not text.strip() or not _normalize(text):
        raise ValueError("Expected non-empty text")
    normalized = _normalize(text)
    if (_PATTERN.search(normalized) or normalized == "one piece"
            or re.search(r"\bone piece (?:style|universe|pirates|franchise)\b", normalized)):
        raise ValueError("Use an original character, appearance and setting instead of a named reference.")


def check_fields(value):
    if isinstance(value, str):
        check_text(value)
    elif isinstance(value, list):
        for item in value:
            check_fields(item)
    elif isinstance(value, dict):
        for item in value.values():
            check_fields(item)
