"""Allowlist of everyday standalone replies that skip Layer 2 ML scoring (rules and session risk still run)."""

import re
from typing import FrozenSet

_WHITESPACE_RE = re.compile(r"\s+")
_END_PUNCT_RE = re.compile(r"[.!?]+$")

# 52 general English standalone greetings, acknowledgments, polite replies, and farewells.
EVERYDAY_REPLIES: FrozenSet[str] = frozenset({
    # Greetings
    "hi",
    "hello",
    "hey",
    "hii",
    "hiya",
    "yo",
    "sup",
    "good morning",
    "good afternoon",
    "good evening",
    "good night",
    "howdy",
    "hi there",
    "hello there",
    "hey there",
    "how are you",
    "what's up",
    "whats up",
    # Acknowledgments & short replies
    "ok",
    "okay",
    "k",
    "yes",
    "yeah",
    "yep",
    "yup",
    "no",
    "nope",
    "nah",
    "sure",
    "maybe",
    "alright",
    "all right",
    "got it",
    "gotcha",
    "understood",
    "makes sense",
    "sounds good",
    "fine",
    "agreed",
    "right",
    "done",
    "noted",
    "will do",
    "no problem",
    "no worries",
    # Reactions, thanks & goodbyes
    "cool",
    "nice",
    "great",
    "awesome",
    "perfect",
    "thanks",
    "thank you",
    "thanks a lot",
    "thank you so much",
    "cheers",
    "you're welcome",
    "bye",
    "goodbye",
    "see you",
    "see you later",
    "take care",
    "have a great day",
})


def normalize_everyday_reply(text: str) -> str:
    """Normalize whitespace, trailing end punctuation, and case without stripping internal/invisible chars."""
    if not isinstance(text, str):
        return ""
    collapsed = _WHITESPACE_RE.sub(" ", text).strip()
    without_end_punct = _END_PUNCT_RE.sub("", collapsed).strip()
    return without_end_punct.lower()


def is_everyday_reply(text: str) -> bool:
    """Return True iff the ENTIRE message matches an entry in EVERYDAY_REPLIES."""
    normalized = normalize_everyday_reply(text)
    return bool(normalized) and normalized in EVERYDAY_REPLIES
