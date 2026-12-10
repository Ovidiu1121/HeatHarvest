"""Curated knowledge cards: the only documents the assistant may send to a provider.

Cards live in app/assistant/knowledge/*.md. A card without `external_processing: allowed` is refused, so
restricted material (for example anything derived from the AIM Space package, RH-26) can never be sent.
Routing is keyword based: the knowledge base is small, so no embeddings are needed.
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
ALWAYS_INCLUDED = "kb:house-rules"
MAX_CARDS = 4


class KnowledgeError(ValueError):
    pass


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    topics: tuple[str, ...]
    sources: tuple[str, ...]
    body: str


def _parse(path: Path) -> Card:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text.replace("\r\n", "\n"), re.S)
    if not match:
        raise KnowledgeError(f"{path.name}: missing front matter")
    meta: dict[str, str | list[str]] = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        value = re.sub(r"\s+#\s.*$", "", value).strip()  # trailing " # comment"; anchors like a.md#x stay
        if value.startswith("[") and value.endswith("]"):
            meta[key.strip()] = [item.strip() for item in value[1:-1].split(",") if item.strip()]
        else:
            meta[key.strip()] = value
    if meta.get("external_processing") != "allowed":
        raise KnowledgeError(f"{path.name}: external_processing must be 'allowed'")
    card_id, title = meta.get("id"), meta.get("title")
    if not isinstance(card_id, str) or not card_id.startswith("kb:") or not isinstance(title, str) or not title:
        raise KnowledgeError(f"{path.name}: id and title are required")
    topics = meta.get("topics") or []
    sources = meta.get("sources") or []
    return Card(card_id, title, tuple(t.lower() for t in topics), tuple(sources), match.group(2).strip())


def load_cards(directory: Path = KNOWLEDGE_DIR) -> dict[str, Card]:
    """Read every card in the directory. Only this directory is ever read; no path comes from a request."""
    cards: dict[str, Card] = {}
    for path in sorted(directory.glob("*.md")):
        card = _parse(path)
        if card.id in cards:
            raise KnowledgeError(f"duplicate card id {card.id}")
        cards[card.id] = card
    if ALWAYS_INCLUDED not in cards:
        raise KnowledgeError(f"{ALWAYS_INCLUDED} is required")
    return cards


@lru_cache(maxsize=1)
def cards() -> dict[str, Card]:
    return load_cards()


def _words(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return set(re.findall(r"[a-z0-9]+", folded))


def _topic_score(card: Card, words: set[str]) -> int:
    score = 0
    for topic in card.topics:
        topic_words = _words(topic)
        if len(topic_words) > 1 and topic_words <= words:
            score += 2
        elif len(topic_words) == 1:
            (word,) = topic_words
            # Prefix match for inflected forms (scor -> scorul, consumer -> consumers).
            if word in words or (len(word) >= 4 and any(w.startswith(word) for w in words)):
                score += 1
    return score


def route(question: str, hints: list[str], available: dict[str, Card] | None = None) -> list[Card]:
    """Pick the cards whose topics best match the question and context hints, house rules first."""
    available = available if available is not None else cards()
    # The question counts twice as much as the context hints (selected text, metric), so a
    # selection about one topic does not outweigh what was actually asked.
    question_words, hint_words = _words(question), _words(" ".join(hints))
    scored = []
    for card in available.values():
        if card.id == ALWAYS_INCLUDED:
            continue
        score = 2 * _topic_score(card, question_words) + _topic_score(card, hint_words)
        if score:
            scored.append((score, card.id, card))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = [available[ALWAYS_INCLUDED]] + [card for _, _, card in scored[: MAX_CARDS - 1]]
    return chosen


def best_card(question: str, hints: list[str]) -> Card | None:
    """The single best matching card, used as a deterministic answer when the provider is unavailable."""
    routed = route(question, hints)
    return routed[1] if len(routed) > 1 else None
