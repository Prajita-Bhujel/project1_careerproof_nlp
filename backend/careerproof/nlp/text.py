"""Text preprocessing: cleaning, tokenisation, stemming, sentence splitting
and a small TF-IDF model. Pure Python, no model downloads.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)
_SPACE_LIKE = re.compile(r"[  -   　\t]+")
_MULTI_SPACE = re.compile(r" {2,}")

# Bullet glyphs seen in PDF and DOCX exports, including Symbol/Wingdings private-use points.
BULLET_CHARS = "•●▪■◦‣⁃➢✓✔▸►◆◇∙·→➤❖○□★☆▶"
_BULLET_PREFIX = re.compile(r"^\s*(?:[" + re.escape(BULLET_CHARS) + r"]|[-*–—](?=\s)|\(?\d{1,2}[.)](?=\s+[A-Za-z]))\s*")


def clean_text(text: str) -> str:
    """Normalise unicode and whitespace without changing words."""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _SPACE_LIKE.sub(" ", text)
    text = text.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    lines = [_MULTI_SPACE.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(lines)


def strip_bullet(line: str) -> tuple[str, bool]:
    """Return the line without a leading bullet marker and whether one was present."""
    m = _BULLET_PREFIX.match(line)
    if m and m.end() < len(line):
        return line[m.end():].strip(), True
    return line.strip(), False


# ---------------------------------------------------------------------------
# Tokenisation and stop words
# ---------------------------------------------------------------------------

_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[.+#\-'][A-Za-z0-9+#]+)*[+#]*|\d+(?:\.\d+)?")

STOPWORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before being below
    between both but by can could did do does doing down during each few for from further had has have
    having he her here hers herself him himself his how i if in into is it its itself just me more most my
    myself no nor not now of off on once only or other our ours ourselves out over own same she should so
    some such than that the their theirs them themselves then there these they this those through to too
    under until up very was we were what when where which while who whom why will with would you your yours
    yourself yourselves etc via per also using use used within across among upon well including include
    includes like e.g i.e""".split()
)

# Words that carry no requirement content in job descriptions.
REQUIREMENT_FILLER = frozenset(
    """experience experienced knowledge knowledgeable ability able skill skills strong good excellent solid
    basic sound understanding familiarity familiar proficiency proficient working work hands-on hands
    practical required requirement requirements preferred plus must should demonstrated proven relevant
    related similar exposure competency competencies concepts concept fundamentals fundamental principles
    background year years minimum least candidate candidates role position job ideal level degree knowhow
    comfortable capable effectively efficient efficiently desirable advantage bonus nice have having
    preferably ideally least prior previous various other new latest modern tools tool technologies
    technology framework frameworks environment environments""".split()
)


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def content_tokens(text: str, extra_stop: Iterable[str] = ()) -> list[str]:
    extra = set(extra_stop)
    out = []
    for tok in tokenize(text):
        low = tok.lower().strip(".'-")
        if not low or low in STOPWORDS or low in extra or low.isdigit():
            continue
        out.append(low)
    return out


# ---------------------------------------------------------------------------
# Porter stemmer (Porter, 1980)
# ---------------------------------------------------------------------------


class PorterStemmer:
    _step2 = (
        ("ational", "ate"), ("tional", "tion"), ("enci", "ence"), ("anci", "ance"), ("izer", "ize"),
        ("bli", "ble"), ("alli", "al"), ("entli", "ent"), ("eli", "e"), ("ousli", "ous"),
        ("ization", "ize"), ("ation", "ate"), ("ator", "ate"), ("alism", "al"), ("iveness", "ive"),
        ("fulness", "ful"), ("ousness", "ous"), ("aliti", "al"), ("iviti", "ive"), ("biliti", "ble"),
        ("logi", "log"),
    )
    _step3 = (
        ("icate", "ic"), ("ative", ""), ("alize", "al"), ("iciti", "ic"), ("ical", "ic"), ("ful", ""), ("ness", ""),
    )
    _step4 = (
        "al", "ance", "ence", "er", "ic", "able", "ible", "ant", "ement", "ment", "ent", "ion", "ou",
        "ism", "ate", "iti", "ous", "ive", "ize",
    )

    @staticmethod
    def _cons(w: str, i: int) -> bool:
        ch = w[i]
        if ch in "aeiou":
            return False
        if ch == "y":
            return i == 0 or not PorterStemmer._cons(w, i - 1)
        return True

    def _m(self, w: str) -> int:
        n, i, length = 0, 0, len(w)
        while i < length and self._cons(w, i):
            i += 1
        while i < length:
            while i < length and not self._cons(w, i):
                i += 1
            if i >= length:
                break
            while i < length and self._cons(w, i):
                i += 1
            n += 1
        return n

    def _has_vowel(self, w: str) -> bool:
        return any(not self._cons(w, i) for i in range(len(w)))

    def _double_cons(self, w: str) -> bool:
        return len(w) >= 2 and w[-1] == w[-2] and self._cons(w, len(w) - 1)

    def _cvc(self, w: str) -> bool:
        if len(w) < 3:
            return False
        if not self._cons(w, len(w) - 1) or self._cons(w, len(w) - 2) or not self._cons(w, len(w) - 3):
            return False
        return w[-1] not in "wxy"

    def stem(self, word: str) -> str:
        w = word.lower()
        if len(w) <= 2 or not w.isalpha():
            return w
        # Step 1a
        if w.endswith("sses"):
            w = w[:-2]
        elif w.endswith("ies"):
            w = w[:-2]
        elif w.endswith("ss"):
            pass
        elif w.endswith("s"):
            w = w[:-1]
        # Step 1b
        trimmed = False
        if w.endswith("eed"):
            if self._m(w[:-3]) > 0:
                w = w[:-1]
        elif w.endswith("ed") and self._has_vowel(w[:-2]):
            w, trimmed = w[:-2], True
        elif w.endswith("ing") and self._has_vowel(w[:-3]):
            w, trimmed = w[:-3], True
        if trimmed:
            if w.endswith(("at", "bl", "iz")):
                w += "e"
            elif self._double_cons(w) and w[-1] not in "lsz":
                w = w[:-1]
            elif self._m(w) == 1 and self._cvc(w):
                w += "e"
        # Step 1c
        if w.endswith("y") and self._has_vowel(w[:-1]):
            w = w[:-1] + "i"
        # Step 2
        for suffix, rep in self._step2:
            if w.endswith(suffix):
                if self._m(w[: -len(suffix)]) > 0:
                    w = w[: -len(suffix)] + rep
                break
        # Step 3
        for suffix, rep in self._step3:
            if w.endswith(suffix):
                if self._m(w[: -len(suffix)]) > 0:
                    w = w[: -len(suffix)] + rep
                break
        # Step 4
        for suffix in self._step4:
            if w.endswith(suffix):
                stem = w[: -len(suffix)]
                if self._m(stem) > 1:
                    if suffix == "ion":
                        if stem and stem[-1] in "st":
                            w = stem
                    else:
                        w = stem
                break
        # Step 5a
        if w.endswith("e"):
            stem = w[:-1]
            m = self._m(stem)
            if m > 1 or (m == 1 and not self._cvc(stem)):
                w = stem
        # Step 5b
        if self._m(w) > 1 and self._double_cons(w) and w.endswith("l"):
            w = w[:-1]
        return w


_STEMMER = PorterStemmer()


@lru_cache(maxsize=20000)
def stem(word: str) -> str:
    return _STEMMER.stem(word)


def stems(text: str, extra_stop: Iterable[str] = ()) -> list[str]:
    return [stem(t) for t in content_tokens(text, extra_stop)]


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------

_ABBREVIATIONS = {
    "e.g", "i.e", "etc", "vs", "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "pvt", "ltd", "inc", "co", "no",
    "b.sc", "m.sc", "b.e", "m.e", "b.tech", "m.tech", "st", "approx", "dept", "govt", "univ", "b.a", "m.a",
    "ph.d", "u.s", "u.k", "b.b.a", "b.b.s", "m.b.a", "b.i.t", "b.c.a", "hons", "jan", "feb", "mar", "apr",
    "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "fig", "ref", "ver", "v",
}
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")


def split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    parts = _SENTENCE_BREAK.split(text)
    merged: list[str] = []
    for part in parts:
        if merged:
            prev = merged[-1]
            last_word = prev.rstrip(".!?").split()[-1].lower() if prev.split() else ""
            if last_word in _ABBREVIATIONS or re.fullmatch(r"[a-z]", last_word or "x") or re.search(r"\b[A-Z]\.$", prev):
                merged[-1] = prev + " " + part
                continue
        merged.append(part)
    return [s.strip() for s in merged if s.strip()]


# ---------------------------------------------------------------------------
# TF-IDF similarity (lexical-semantic assistance, not proof)
# ---------------------------------------------------------------------------


class TfidfIndex:
    """Cosine similarity over stemmed content words of a small document set."""

    def __init__(self, documents: Sequence[str]):
        self._docs = [Counter(stems(d)) for d in documents]
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(doc.keys())
        n = len(self._docs)
        self._idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}
        self._default_idf = math.log(n + 1) + 1.0
        self._vectors = [self._weight(doc) for doc in self._docs]

    def _weight(self, counts: Counter[str]) -> dict[str, float]:
        vec = {t: (1 + math.log(c)) * self._idf.get(t, self._default_idf) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def similarity(self, query: str, doc_index: int) -> float:
        q = self._weight(Counter(stems(query)))
        d = self._vectors[doc_index]
        return sum(w * d.get(t, 0.0) for t, w in q.items())

    def rank(self, query: str, limit: int = 5, threshold: float = 0.0) -> list[tuple[int, float]]:
        q = self._weight(Counter(stems(query)))
        scored = []
        for i, d in enumerate(self._vectors):
            s = sum(w * d.get(t, 0.0) for t, w in q.items())
            if s > threshold:
                scored.append((i, s))
        scored.sort(key=lambda x: -x[1])
        return scored[:limit]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_METRIC = re.compile(
    r"(\b\d+(?:\.\d+)?\s?(?:%|percent\b|x\b|k\b|\+)|"
    r"\b\d[\d,]*(?:\.\d+)?\s+(?:users|students|customers|clients|downloads|requests|records|rows|images|hours|days|"
    r"weeks|members|people|participants|teams|projects|pages|screens|features|modules|endpoints|apis|tables|"
    r"attendees|volunteers|schools|lines|transactions|orders|products|visitors|followers|subscribers|reports|"
    r"tickets|issues|bugs|tests|test cases|datasets|samples|accounts|branches|devices|sites|languages|languages)\b|"
    r"\b(?:by|over|than|of|to)\s+\d[\d,]*(?:\.\d+)?\s?%?|"
    r"\baccuracy of\s+\d|\bNPR\s?\d|\bRs\.?\s?\d|\$\s?\d)",
    re.IGNORECASE,
)


def has_metric(text: str) -> bool:
    """True when the text states a quantity that is not just a year or version."""
    stripped = _YEAR.sub("", text)
    return bool(_METRIC.search(stripped))


def word_count(text: str) -> int:
    return len(tokenize(text))


def normalise_key(text: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", text.lower()).strip()
