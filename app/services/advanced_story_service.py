"""
advanced_story_service.py
Provides StoryStyle / StoryTone enums, sentiment analysis, text summarization.
NO circular imports — this file imports ONLY from the standard library.
"""

from enum import Enum


class StoryStyle(Enum):
    EPIC        = "epic"
    ROMANTIC    = "romantic"
    HORROR      = "horror"
    SCIFI       = "scifi"
    FANTASY     = "fantasy"
    COMEDY      = "comedy"
    MYSTERY     = "mystery"
    ADVENTURE   = "adventure"
    DRAMA       = "drama"
    NOIR        = "noir"


class StoryTone(Enum):
    FORMAL        = "formal"
    CASUAL        = "casual"
    LYRICAL       = "lyrical"
    IRONIC        = "ironic"
    INSPIRATIONAL = "inspirational"


POSITIVE_WORDS = {
    "love", "beautiful", "amazing", "wonderful", "great", "happy",
    "joy", "excellent", "fantastic", "brilliant", "hero", "triumph",
    "victory", "glory", "hope", "light", "brave", "strong", "kind",
    "peace", "success", "laugh", "smile", "win", "best",
}

NEGATIVE_WORDS = {
    "dark", "fear", "horror", "terrible", "awful", "hate", "death",
    "evil", "destroy", "lost", "sad", "cry", "fail", "doom", "curse",
    "pain", "suffer", "despair", "shadow", "terror", "dread", "bleed",
    "corrupt", "ruin", "chaos", "nightmare",
}


def analyze_sentiment(text: str) -> dict:
    words = text.lower().split()
    pos   = sum(1 for w in words if w.strip(".,!?") in POSITIVE_WORDS)
    neg   = sum(1 for w in words if w.strip(".,!?") in NEGATIVE_WORDS)
    total = pos + neg or 1
    score = pos / total

    if score > 0.6:
        sentiment = "positive"
    elif score < 0.4:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    return {
        "sentiment":      sentiment,
        "score":          round(score, 2),
        "positive_count": pos,
        "negative_count": neg,
    }


def summarize_text(text: str, max_sentences: int = 2) -> str:
    sentences = [
        s.strip()
        for s in text.replace("!", ".").replace("?", ".").split(".")
        if s.strip()
    ]
    return ". ".join(sentences[:max_sentences]) + ("." if sentences else "")
