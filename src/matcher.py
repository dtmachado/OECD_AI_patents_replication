"""Keyword matcher reproducing the OECD (2025) text preparation:
tokenisation, stopword removal, alphanumeric retention, stemming, exact phrase
match (with a word gap allowed for the "(…) transformer" key phrases).

English (all texts), French/German (Snowball, token based) and Chinese/Japanese/
Korean (substring based, whitespace removed). Every hit is reported with the
canonical English keyword of Table A B.1.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import ahocorasick
import snowballstemmer

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / 'config'
GAP = '(…)'
MAX_GAP_TOKENS = 4      # words allowed between the two parts of a gap phrase
MAX_GAP_CHARS = 12      # characters allowed for CJK gap phrases
SENT_SPLIT = re.compile(r'[.;:!?\n\r。；：！？]+')
# English keywords matched on raw (unstemmed) tokens to avoid stem over-reach
# ("embedding" -> "embed" would also match "embedded").
RAW_EN = {'embedding': r'embeddings?'}


def _strip_accents(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))


def _stopwords(lang: str) -> frozenset[str]:
    words = (CFG / 'stopwords' / f'{lang}.txt').read_text(encoding='utf-8').split()
    if lang == 'english':
        words = [_strip_accents(w) for w in words]
    return frozenset(w.lower() for w in words)


_BRIT = [(re.compile(r'isation(s?)$'), r'ization\1'), (re.compile(r'is(e|ed|es|ing)$'), r'iz\1'),
         (re.compile(r'^neighbour'), 'neighbor'), (re.compile(r'^modell'), 'model')]


def _americanise(tok: str) -> str:
    if len(tok) < 6:
        return tok
    for pat, rep in _BRIT:
        tok = pat.sub(rep, tok)
    return tok


class TokenPipeline:
    """Latin-script pipeline: sentences -> tokens -> stopwords out -> stems."""

    def __init__(self, lang: str):
        self.lang = lang
        self.stop = _stopwords(lang)
        self.stemmer = snowballstemmer.stemmer(lang)
        if lang == 'english':
            self.tok_re = re.compile(r'[a-z0-9]+')
        else:
            self.tok_re = re.compile(r'[^\W_]+')
        self.stem = lru_cache(maxsize=500_000)(self._stem)

    def _stem(self, tok: str) -> str:
        if self.lang == 'english':
            tok = _americanise(tok)
        return self.stemmer.stemWord(tok)

    def normalise(self, text: str) -> str:
        text = unicodedata.normalize('NFKC', text).lower()
        if self.lang == 'english':
            text = _strip_accents(text)
        return text

    def sentences(self, text: str) -> list[list[str]]:
        """Raw (unstemmed, stopword-free) tokens per sentence."""
        out = []
        for s in SENT_SPLIT.split(self.normalise(text)):
            toks = [t for t in self.tok_re.findall(s) if t not in self.stop]
            if toks:
                out.append(toks)
        return out

    def phrase(self, text: str) -> str:
        toks = [t for s in self.sentences(text) for t in s]
        return ' '.join(self.stem(t) for t in toks)


class LatinMatcher:
    def __init__(self, lang: str, terms: list[tuple[str, str]]):
        """terms: (keyword_en, term) pairs. term may contain '(…)' or end with '*' (prefix)."""
        self.pipe = TokenPipeline(lang)
        self.ac = ahocorasick.Automaton()
        keys: dict[str, set[str]] = {}
        self.regex_rules: list[tuple[re.Pattern, str, str]] = []  # (pattern, kw, on 'raw'|'stem')
        for kw, term in terms:
            if GAP in term:
                left, right = (self.pipe.phrase(p) for p in term.split(GAP))
                if lang == 'english' and term.strip().endswith('transformer'):
                    # keep the polysemic "transformer" literal (not stem "transform")
                    left_raw = re.escape(left)
                    pat = rf'(?:^| ){left_raw}\w*(?: \S+){{0,{MAX_GAP_TOKENS}}} transformers?(?: |$)'
                    self.regex_rules.append((re.compile(pat), kw, 'mixed'))
                else:
                    pat = rf'(?:^| ){re.escape(left)}(?: \S+){{0,{MAX_GAP_TOKENS}}} {re.escape(right)}(?: |$)'
                    self.regex_rules.append((re.compile(pat), kw, 'stem'))
            elif term.endswith('*'):
                raw = ' '.join(t for s in self.pipe.sentences(term[:-1]) for t in s)
                self.regex_rules.append((re.compile(rf'(?:^| ){re.escape(raw)}\w*'), kw, 'raw'))
            elif lang == 'english' and kw in RAW_EN and term == kw:
                self.regex_rules.append((re.compile(rf'(?:^| ){RAW_EN[kw]}(?: |$)'), kw, 'raw'))
            else:
                key = self.pipe.phrase(term)
                if key:
                    keys.setdefault(f' {key} ', set()).add(kw)
        for k, kws in keys.items():
            self.ac.add_word(k, frozenset(kws))
        self.collisions = {k: sorted(v) for k, v in keys.items() if len(v) > 1}
        self.ac.make_automaton()

    def match(self, text: str | None) -> set[str]:
        if not text:
            return set()
        sents = self.pipe.sentences(text)
        if not sents:
            return set()
        stem = self.pipe.stem
        stem_sents = [' '.join(stem(t) for t in s) for s in sents]
        raw_sents = [' '.join(s) for s in sents]
        # 'mixed' = stemmed tokens except the literal last token
        hits: set[str] = set()
        haystack = ' ' + ' | '.join(stem_sents) + ' '
        for _, kws in self.ac.iter(haystack):
            hits.update(kws)
        for pat, kw, mode in self.regex_rules:
            if kw in hits:
                continue
            if mode == 'stem':
                src = stem_sents
            elif mode == 'raw':
                src = raw_sents
            else:
                src = [' '.join(t if t.startswith('transformer') else stem(t) for t in s)
                       for s in sents]
            if any(pat.search(x) for x in src):
                hits.add(kw)
        return hits


class CJKMatcher:
    def __init__(self, terms: list[tuple[str, str]]):
        self.ac = ahocorasick.Automaton()
        keys: dict[str, set[str]] = {}
        self.gap_rules: list[tuple[re.Pattern, str]] = []
        for kw, term in terms:
            if GAP in term:
                left, right = (self.normalise(x) for x in term.split(GAP))
                self.gap_rules.append((re.compile(
                    re.escape(left) + f'.{{0,{MAX_GAP_CHARS}}}?' + re.escape(right)), kw))
            elif self.normalise(term):
                keys.setdefault(self.normalise(term), set()).add(kw)
        for k, kws in keys.items():
            self.ac.add_word(k, frozenset(kws))
        self.ac.make_automaton()

    @staticmethod
    def normalise(text: str) -> str:
        return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text).lower())

    def match(self, text: str | None) -> set[str]:
        if not text:
            return set()
        t = self.normalise(text)
        hits: set[str] = set()
        for _, kws in self.ac.iter(t):
            hits.update(kws)
        for pat, kw in self.gap_rules:
            if kw not in hits and pat.search(t):
                hits.add(kw)
        return hits


def load_english_terms() -> list[tuple[str, str]]:
    out = []
    with open(CFG / 'keywords_en.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            kw, pt = r['keyword'], r['pattern_type']
            out.append((kw, kw + '*' if pt == 'prefix' else kw))
    return out


def load_translations(lang: str) -> list[tuple[str, str]]:
    p = CFG / 'translations' / f'{lang}.csv'
    valid = {kw for kw, _ in load_english_terms()}
    out = []
    with open(p, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            kw, term = r['keyword_en'].strip(), r['term'].strip()
            if kw in valid and term:
                out.append((kw, term))
    return out


LATIN_LANGS = {'fr': 'french', 'de': 'german'}
CJK_LANGS = ('zh', 'ja', 'ko')


class MultiMatcher:
    def __init__(self):
        self.en = LatinMatcher('english', load_english_terms())
        self.latin = {lg: LatinMatcher(name, load_translations(lg)) for lg, name in LATIN_LANGS.items()}
        self.cjk = {lg: CJKMatcher(load_translations(lg)) for lg in CJK_LANGS}

    def match(self, text: str | None, lg: str | None) -> tuple[set[str], set[str]]:
        """Return (english-canonical keywords, set of match sources) for one text."""
        if not text:
            return set(), set()
        hits = self.en.match(text)
        src = {'en'} if hits else set()
        m = self.latin.get(lg) or self.cjk.get(lg)
        if m is not None:
            h = m.match(text) - hits
            if h:
                hits |= h
                src.add(lg)
        return hits, src
