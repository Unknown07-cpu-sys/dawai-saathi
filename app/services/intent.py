"""Cleaning, clause splitting and phrase matching for typed elder replies.

MILESTONE 4, STAGE 1. This file does NOT decide what the elder meant yet. It only prepares
the typed text so that the decision (Stage 2) is made on clean, comparable words.

The three jobs of this file
    1. prepare(text)         turns what a person typed into clean words, grouped in clauses
    2. get_lexicon()         turns the word lists of lexicon.py into the same clean form
    3. PhraseSet             finds a list of known phrases inside a list of words

Why a clause is a thing: "le li, nahi li" says two different things. Each clause is judged
alone later, so the two sides cannot be mixed up. A clause ends at , ; : . ! ? | or a danda,
and at a joining word such as aur / par / lekin / but / and (see CONJUNCTIONS in lexicon.py).

What the cleaning does, in order (all of it plain Python, nothing is downloaded)
    - apostrophes are deleted:                    don't -> dont
    - Unicode NFKC:                               full-width letters become normal letters
    - Devanagari (and any other non-ASCII) digits become ASCII digits: the Devanagari 112 -> 112
    - zero-width joiners, direction marks, the byte-order mark and emoji selectors are deleted
    - the Devanagari nukta (the dot under a letter) is deleted ONLY after the five letters
      ja, pha, kha, dda, ddha, where the dotted and the plain spelling are both in everyday use
      (dhadkan with and without the dot are the same word). After every other letter the nukta is
      KEPT, so no other pair of letters is merged by accident.
    - chandrabindu becomes anusvara (the two spellings of "yes" become the same word), but the dot
      itself is NEVER deleted: "saas" (mother-in-law) stays different from "saans" (breath)
    - vowel signs are never merged: i and ii, u and uu, a and aa stay different letters
    - accents on Latin letters are removed:       e-acute -> e
    - capital letters become small letters
    - everything that is not a letter, a number or a Devanagari vowel sign becomes a space
    - repeated Latin letters are squeezed:        nahiii -> nahi, haan -> han
      EXCEPT the Hindi "chh": it keeps its two h, so "chhoot" (slipped away) is not "chot" (injury)
    - a number and a letter typed together are two words: 2goli -> 2 goli
    - the spellings of "nahi" listed in lexicon.SPELLING_VARIANTS become one word:
      nhi, nahin, nahee, nhin, nehi -> nahi (and the Devanagari spellings -> the standard one)
The word lists go through exactly the same steps, so a typed word and a listed word are equal
if and only if they look the same after cleaning.

Two views of one reply (see Prepared)
    - clauses: the reply cut at punctuation and at joining words (aur, par, ya ...). Most lists
      are matched clause by clause, so "le li par nahi li" is two statements.
    - whole_tokens: the same words in order, with the joining words KEPT. A few lists must be
      matched on this view, because their phrases contain a joining word ("ek aur goli le li":
      the phrase "ek aur" would be cut in two by the clause view). lexicon.WHOLE_REPLY_LISTS
      says which lists those are, and CompiledLexicon.find() picks the right view for each.

Two traps this file avoids, both checked by tests/test_intent_cleaning.py
    - Python's \\w regular expression cuts a Devanagari word at its vowel signs
      (the Hindi word for "no" would be cut after its first two letters). Words are therefore
      split by Unicode CATEGORY instead.
    - Windows consoles and text files often use a code page that cannot hold Devanagari.
      This file is plain ASCII (non-English characters are written as \\u escapes), and the
      word lists live in lexicon.py, which Python always reads as UTF-8.

There is no fuzzy matching on purpose. A spelling that is not listed is simply not recognised,
and not recognised means "ask again", never "taken".
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache

from app.services import lexicon

# ---------------------------------------------------------------------------
# Characters with a special meaning for the cleaning (written with chr() on purpose,
# so that this file stays plain ASCII)
# ---------------------------------------------------------------------------
_NUKTA = chr(0x093C)  # the dot under some Devanagari letters
_CANDRABINDU = chr(0x0901)  # the moon-dot, as in the Hindi "yes"
_ANUSVARA = chr(0x0902)  # the plain dot, as in the Hindi "no"

# The nukta is deleted only straight after one of these letters (see the top of this file):
# kha U+0916, ja U+091C, dda U+0921, ddha U+0922, pha U+092B. The one-piece forms of these
# letters (U+0959, U+095B, U+095C, U+095D, U+095E) are split into letter + nukta by NFKC first.
# The one-piece forms of ka, ga and ya (U+0958, U+095A, U+095F) keep their nukta on purpose.
_NUKTA_FOLD_LETTERS = frozenset(chr(code) for code in (0x0916, 0x091C, 0x0921, 0x0922, 0x092B))

# Apostrophes and look-alikes are DELETED (not turned into a space) so that "don't" becomes "dont".
# U+00B4 is deleted before NFKC because NFKC would turn it into a space plus a loose accent.
_DELETE = str.maketrans("", "", "'" + "".join(chr(code) for code in (0x2018, 0x2019, 0x02BC, 0x0060, 0x00B4)))

# Punctuation that ends a clause. A hyphen or a slash does NOT: "le-li" is one phrase.
# Besides , ; : . ! ? | these are: the Devanagari danda (U+0964) and double danda (U+0965),
# the Arabic comma (U+060C), semicolon (U+061B) and question mark (U+061F), and two East-Asian clause marks.
_ARABIC_QUESTION_MARK = chr(0x061F)
_CLAUSE_BREAKS = frozenset(",;:.!?|") | {
    chr(code) for code in (0x0964, 0x0965, 0x060C, 0x061B, 0x061F, 0x3001, 0x3002)
}


class LexiconError(ValueError):
    """A word list entry is unusable (for example it contains only punctuation)."""


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def _is_variation_selector(ch: str) -> bool:
    code = ord(ch)
    return 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def _strip_accents(ch: str) -> str:
    """e-acute -> e, I-with-dot -> I. Only used for Latin letters; Devanagari vowel signs must be kept."""
    return "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))


def _normalize(text: str) -> str:
    """The character-level steps of the list at the top of the file. Punctuation is still present here."""
    text = unicodedata.normalize("NFKC", text.translate(_DELETE)).translate(_DELETE)
    kept: list[str] = []
    for ch in text:
        if unicodedata.category(ch) == "Cf" or _is_variation_selector(ch):
            continue  # zero-width joiner, direction mark, BOM, soft hyphen, emoji selector
        if ch == _NUKTA:
            if kept and kept[-1] in _NUKTA_FOLD_LETTERS:
                continue  # the dotted and the plain spelling of ja, pha, kha, dda, ddha are one word
            # after any other letter the nukta stays, so that other letters are never merged
        elif ch == _CANDRABINDU:
            ch = _ANUSVARA
        elif ord(ch) > 127:
            if unicodedata.category(ch) == "Nd":
                ch = chr(ord("0") + unicodedata.decimal(ch))  # the Devanagari 112 becomes 112
            elif unicodedata.name(ch, "").startswith("LATIN"):
                ch = _strip_accents(ch)
        kept.append(ch)
    return "".join(kept).casefold()


def _collapse_repeats(word: str) -> str:
    """nahiii -> nahi. Only the letters a-z are squeezed; Devanagari and digits are left alone.

    One exception: the Hindi sound written "chh" keeps its two h. An h typed right after a c
    is squeezed to "h" if it is alone (ch) and to "hh" if it is repeated (chh, chhh, chhhh ...).
    So "chhoot" (slipped away) becomes "chhot" and stays different from "chot" (injury), while
    an expressive "chhhhoot" still becomes the same word as "chhoot". Nothing else is exempt.
    """
    out: list[str] = []
    position = 0
    while position < len(word):
        ch = word[position]
        end = position
        while end < len(word) and word[end] == ch:
            end += 1
        run = end - position
        if not ("a" <= ch <= "z"):
            keep = run  # Devanagari letters, vowel signs and digits are never squeezed
        elif ch == "h" and out and out[-1] == "c" and run >= 2:
            keep = 2  # "chh" is a real spelling, not an expressive repetition
        else:
            keep = 1
        out.extend(ch * keep)
        position = end
    return "".join(out)


def _split_words(text: str) -> list[str]:
    """Split by Unicode category: letters and numbers belong to a word, and so do Devanagari
    vowel signs (category Mn/Mc) when they follow a letter. Everything else separates words.
    A number and a letter typed together are two words: "2goli" becomes "2" and "goli"
    (this also holds across scripts, so "2" + a Devanagari "goli" is split the same way).
    The spelling variants are NOT applied here (see _words).
    """
    words: list[str] = []
    current: list[str] = []
    current_is_number = False
    for ch in text:
        category = unicodedata.category(ch)
        if category[0] in "LN":
            is_number = category[0] == "N"
            if current and is_number != current_is_number:
                words.append(_collapse_repeats("".join(current)))
                current = []
            current.append(ch)
            current_is_number = is_number
        elif category in ("Mn", "Mc") and current:
            current.append(ch)
        elif current:
            words.append(_collapse_repeats("".join(current)))
            current = []
    if current:
        words.append(_collapse_repeats("".join(current)))
    return words


@cache
def _spelling_variants() -> dict[str, str]:
    """lexicon.SPELLING_VARIANTS as {clean variant word: clean standard word}.

    Both sides go through the same cleaning as typed text, so the table can be written in the
    natural spelling. A line that does not clean to exactly one word on each side is refused.
    """
    table: dict[str, str] = {}
    for standard, variants in lexicon.SPELLING_VARIANTS:
        standard_words = _split_words(_normalize(standard))
        if len(standard_words) != 1:
            raise LexiconError(f"spelling_variants: the standard spelling {ascii(standard)} must be one word")
        for variant in variants:
            variant_words = _split_words(_normalize(variant))
            if len(variant_words) != 1:
                raise LexiconError(f"spelling_variants: the entry {ascii(variant)} must be one word")
            if variant_words[0] != standard_words[0]:
                if table.get(variant_words[0], standard_words[0]) != standard_words[0]:
                    raise LexiconError(f"spelling_variants: {ascii(variant)} is listed under two different standard spellings")
                table[variant_words[0]] = standard_words[0]
    for standard, _ in lexicon.SPELLING_VARIANTS:
        if _split_words(_normalize(standard))[0] in table:
            raise LexiconError(f"spelling_variants: {ascii(standard)} is a standard spelling and also a variant")
    return table


def _words(text: str) -> list[str]:
    """The clean words of a text: split, repeated letters squeezed, spelling variants made standard."""
    variants = _spelling_variants()
    return [variants.get(word, word) for word in _split_words(text)]


def phrase_tokens(text: str) -> tuple[str, ...]:
    """The clean words of a phrase, with no clause splitting. Used for the word lists."""
    return tuple(_words(_normalize(text)))


@cache
def _conjunction_tokens() -> frozenset[str]:
    return frozenset(token for word in lexicon.CONJUNCTIONS for token in phrase_tokens(word))


# ---------------------------------------------------------------------------
# Clauses
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Prepared:
    """A typed reply after cleaning.

    original           exactly what was typed (never changed)
    clauses            the words, grouped in clauses. Joining words are not part of any clause.
    has_question_mark  the text contained a question mark (an ordinary ? or an Arabic one)
    whole_tokens       ALL words in order, ignoring punctuation, with the joining words KEPT.
                       Lists whose phrases contain a joining word ("ek aur", "ya nahi") are
                       matched on this view (lexicon.WHOLE_REPLY_LISTS).
    """

    original: str
    clauses: tuple[tuple[str, ...], ...]
    has_question_mark: bool
    whole_tokens: tuple[str, ...]

    @property
    def tokens(self) -> tuple[str, ...]:
        """All words in order, ignoring clause borders. Joining words are not included."""
        return tuple(token for clause in self.clauses for token in clause)


def _split_on_breaks(text: str) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    for ch in text:
        if ch in _CLAUSE_BREAKS:
            chunks.append("".join(current))
            current = []
        else:
            current.append(ch)
    chunks.append("".join(current))
    return chunks


def _split_on_conjunctions(words: Sequence[str], conjunctions: frozenset[str]) -> list[tuple[str, ...]]:
    parts: list[tuple[str, ...]] = []
    current: list[str] = []
    for word in words:
        if word in conjunctions:
            if current:
                parts.append(tuple(current))
                current = []
        else:
            current.append(word)
    if current:
        parts.append(tuple(current))
    return parts


def prepare(text: str) -> Prepared:
    """Clean a typed reply and split it into clauses. Never raises for any text, however odd."""
    if not isinstance(text, str):
        raise TypeError("prepare() needs text (a str), not " + type(text).__name__)
    normalized = _normalize(text)
    conjunctions = _conjunction_tokens()
    chunks = [_words(chunk) for chunk in _split_on_breaks(normalized)]
    clauses: list[tuple[str, ...]] = []
    for chunk_words in chunks:
        clauses.extend(_split_on_conjunctions(chunk_words, conjunctions))
    return Prepared(
        original=text,
        clauses=tuple(clauses),
        has_question_mark="?" in normalized or _ARABIC_QUESTION_MARK in normalized,
        whole_tokens=tuple(word for chunk_words in chunks for word in chunk_words),
    )


# ---------------------------------------------------------------------------
# Phrase matching
# ---------------------------------------------------------------------------
class PhraseSet:
    """A set of known phrases, each a tuple of clean words. Matching is exact and in order:
    the phrase ("le", "li") is found in ["maine", "le", "li"] but not in ["le", "maine", "li"],
    and a word is never found inside a longer word.
    """

    def __init__(self, phrases: Iterable[Sequence[str]]):
        cleaned = frozenset(tuple(phrase) for phrase in phrases if len(phrase) > 0)
        by_first: dict[str, list[tuple[str, ...]]] = {}
        for phrase in sorted(cleaned):
            by_first.setdefault(phrase[0], []).append(phrase)
        self._phrases = cleaned
        self._by_first = by_first

    @property
    def phrases(self) -> frozenset[tuple[str, ...]]:
        return self._phrases

    @property
    def words(self) -> frozenset[str]:
        """Every single word that appears in any phrase."""
        return frozenset(word for phrase in self._phrases for word in phrase)

    @property
    def single_words(self) -> frozenset[str]:
        """The phrases that are exactly one word."""
        return frozenset(phrase[0] for phrase in self._phrases if len(phrase) == 1)

    def found_in(self, tokens: Sequence[str]) -> tuple[tuple[str, ...], ...]:
        """Every phrase of this set that occurs in `tokens`, sorted, each reported once.
        One pass over the words, so a very long text stays fast.
        """
        found: set[tuple[str, ...]] = set()
        size = len(tokens)
        for position, token in enumerate(tokens):
            for phrase in self._by_first.get(token, ()):
                end = position + len(phrase)
                if end <= size and tuple(tokens[position:end]) == phrase:
                    found.add(phrase)
        return tuple(sorted(found))

    def matches(self, tokens: Sequence[str]) -> bool:
        return bool(self.found_in(tokens))

    def __contains__(self, phrase: object) -> bool:
        return phrase in self._phrases

    def __len__(self) -> int:
        return len(self._phrases)

    def __iter__(self):
        return iter(sorted(self._phrases))


def contains_phrase(tokens: Sequence[str], phrase: Sequence[str]) -> bool:
    """True if `phrase` occurs in `tokens`, in order and without gaps."""
    return len(phrase) > 0 and PhraseSet([tuple(phrase)]).matches(tokens)


# ---------------------------------------------------------------------------
# The word lists, cleaned
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CompiledLexicon:
    """lexicon.py after cleaning. One PhraseSet per list; the field names are the names in
    lexicon.CATEGORIES. What each list is for is explained in lexicon.py.
    """

    conjunctions: PhraseSet
    negations: PhraseSet
    question: PhraseSet
    help: PhraseSet
    taken: PhraseSet
    take_verbs: PhraseSet
    forgot: PhraseSet
    no_fillers: PhraseSet
    repeat: PhraseSet
    affirmative: PhraseSet
    other_time: PhraseSet
    future: PhraseSet
    extra_dose: PhraseSet
    qualifiers: PhraseSet
    other_activity: PhraseSet
    unsure: PhraseSet
    missed: PhraseSet
    descriptors: PhraseSet
    medicine_words: PhraseSet

    def find(self, name: str, prepared: Prepared) -> tuple[tuple[str, ...], ...]:
        """Every phrase of the list `name` that occurs in the reply, sorted, each reported once.

        The list is searched in the view of the reply that suits it:
          - the lists in lexicon.WHOLE_REPLY_LISTS are searched in prepared.whole_tokens, the whole
            reply with its joining words (a phrase such as "ek aur" or "ya nahi" needs them);
          - every other list is searched clause by clause, so a phrase never runs across two
            statements ("le li par nahi li" does not contain the phrase "li nahi").
        This only FINDS words. What a reply means is decided in Stage 2.
        """
        if name == "conjunctions" or name not in lexicon.CATEGORIES:
            raise ValueError(f"{name!r} is not a list that can be searched in a reply")
        phrase_set: PhraseSet = getattr(self, name)
        if name in lexicon.WHOLE_REPLY_LISTS:
            return phrase_set.found_in(prepared.whole_tokens)
        found: set[tuple[str, ...]] = set()
        for clause in prepared.clauses:
            found.update(phrase_set.found_in(clause))
        return tuple(sorted(found))


@cache
def get_lexicon() -> CompiledLexicon:
    """Clean every entry of every list in lexicon.py (once) and return the result.

    Refuses (LexiconError) an entry with no words, a name in WHOLE_REPLY_LISTS that is not a list,
    and an entry of a clause-by-clause list that contains a joining word: such a phrase could
    never be found, because the joining word is cut out of every clause.
    """
    compiled: dict[str, PhraseSet] = {}
    for name, entries in lexicon.CATEGORIES.items():
        phrases = []
        for entry in entries:
            tokens = phrase_tokens(entry)
            if not tokens:
                raise LexiconError(f"{name}: the entry {ascii(entry)} has no words left after cleaning")
            phrases.append(tokens)
        compiled[name] = PhraseSet(phrases)
    for name in lexicon.WHOLE_REPLY_LISTS:
        if name == "conjunctions" or name not in compiled:
            raise LexiconError(f"WHOLE_REPLY_LISTS: {ascii(name)} is not a list that can be searched in a reply")
    joining = compiled["conjunctions"].words
    for name, phrase_set in compiled.items():
        if name == "conjunctions" or name in lexicon.WHOLE_REPLY_LISTS:
            continue
        for phrase in phrase_set:
            if set(phrase) & joining:
                raise LexiconError(
                    f"{name}: the entry {ascii(' '.join(phrase))} contains a joining word, so it could never match. "
                    "Only the lists named in WHOLE_REPLY_LISTS may contain joining words."
                )
    return CompiledLexicon(**compiled)
