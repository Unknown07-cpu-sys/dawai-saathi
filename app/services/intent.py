"""Cleaning, clause splitting, phrase matching and the ten-rule classifier for typed elder replies.

MILESTONE 4, STAGE 1 + STAGE 2. The first part of this file (Stage 1) prepares the typed text so
that it is made of clean, comparable words. The last part (Stage 2, classify) decides what the
reply means, by walking down a fixed ladder of ten rules. The word lists live in lexicon.py and
are never changed by this file.

The four jobs of this file
    1. prepare(text)         turns what a person typed into clean words, grouped in clauses
    2. get_lexicon()         turns the word lists of lexicon.py into the same clean form
    3. PhraseSet             finds a list of known phrases inside a list of words
    4. classify(text, ...)   decides what the reply means: one of six labels and the rule that decided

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
from types import MappingProxyType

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


# ===========================================================================
# STAGE 2: WHAT DID THE ELDER MEAN?   classify(text, reminder_text)
# ===========================================================================
# classify() is a PURE function: text in, a label and a rule id out. It reads no database, no
# clock, no network, and uses no AI model: the same text always gives the same answer.
#
# It walks down a ladder of ten rules. The FIRST rule that matches decides. The order is the safety
# design (approved in the Milestone 4 plan; it must not be changed):
#
#   R1_help               any help / danger / unwell word, even if negated        -> help_requested
#   R2_question           a question mark or a question word                      -> unknown
#   R3_conflict           the reply says "taken" and "not taken" at once          -> unclear
#   R4_not_taken          a clear "not taken": "nahi li", "bhool gaya", bare "nahi" -> reported_not_taken
#   R5_repeat             "dobara batao", "samajh nahi aaya", "repeat"            -> repeat_request
#   R6_negation_other     any other negation: "nahi pata"                         -> unclear
#   R7_other_time_or_dose another day or time, future, extra dose, food, another
#                         medicine, unsure, a described pill                      -> unclear
#   R8_taken              a clear taking statement and nothing above matched      -> reported_taken
#   R9_ambiguous_yes      only "haan", "ji", "yes", "ok", "theek hai"             -> unclear
#   R10_no_match          anything else, emoji only, noise                        -> unknown
#
# Why the order is safe: help comes first, so a sentence with a help word can never end as "taken".
# A question (R2), a conflict (R3) and every negation (R4, R6) come before R8, so none of them can
# become "taken". "kal le li" (yesterday) is stopped by R7. Anything the lists do not recognise ends
# in R10 or R9, which means "ask again", never "taken".
#
# What the ladder reads (the lists are in lexicon.py and are NOT changed here):
#   - help, question, unsure, extra_dose are searched in the WHOLE reply (joining words included);
#   - every other list is searched clause by clause ("le li, nahi li" is two statements);
#   - a negation that is part of a repeat request ("samajh nahi aaya") is not counted as a negation.
#
# The reminder: classify() may be given the spoken name of the medicine being asked about
# (Medicine.spoken_name, for example "BP wali dawa"). A reply that names ANOTHER medicine
# ("sugar wali le li") is then not accepted as taken. The classifier never reads the database:
# the caller passes this one piece of text in.
INTENT_LABELS = (
    "reported_taken",
    "reported_not_taken",
    "help_requested",
    "unclear",
    "unknown",
    "repeat_request",
)

# The ten rules in priority order, each with the label it produces. This table is the ONE place that
# pairs a rule id with a label (tests lock it).
RULES = (
    ("R1_help", "help_requested"),
    ("R2_question", "unknown"),
    ("R3_conflict", "unclear"),
    ("R4_not_taken", "reported_not_taken"),
    ("R5_repeat", "repeat_request"),
    ("R6_negation_other", "unclear"),
    ("R7_other_time_or_dose", "unclear"),
    ("R8_taken", "reported_taken"),
    ("R9_ambiguous_yes", "unclear"),
    ("R10_no_match", "unknown"),
)
RULE_IDS = tuple(rule_id for rule_id, _ in RULES)
RULE_LABELS = MappingProxyType(dict(RULES))


@dataclass(frozen=True)
class Classification:
    """What a reply means. `label` is one of INTENT_LABELS; `rule_id` is the rule of RULES that decided.

    Always build it with _result(), which takes the label from the RULES table, so a rule id and a
    label can never disagree.
    """

    label: str
    rule_id: str


def _result(rule_id: str) -> Classification:
    return Classification(label=RULE_LABELS[rule_id], rule_id=rule_id)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
# A word that cleaning can never produce (a control character is not a letter or a number). It
# replaces the words of a repeat request, so that nothing can be matched across or inside them.
_MASK = "\x00"

# The answers that count as a plain "no" (a bare "nahi", "no", "not yet", "abhi nahi"). Written in
# the standard spelling; the Devanagari word is written with escapes so that this file stays ASCII.
# Only words that are really in the lexicon's negations are used (see _plain_no_words).
_DEVANAGARI_NAHIN = "".join(chr(code) for code in (0x0928, 0x0939, 0x0940, 0x0902))
_PLAIN_NO_WORDS = ("nahi", "no", "nope", "nah", "not", _DEVANAGARI_NAHIN)

# lexicon.QUALIFIERS: the "wali / wala / wale" family always names a medicine ("BP wali"). The
# everyday words ki / ka / ke / ke liye name a medicine ONLY when a medicine word follows
# ("sugar ki goli" yes, "khane ke baad" no). This is the rule written in lexicon.py, section 14.
_CONDITIONAL_QUALIFIER_WORDS = (
    "ki", "ka", "ke", "ke liye",
    "".join(chr(code) for code in (0x0915, 0x0940)),  # ki
    "".join(chr(code) for code in (0x0915, 0x093E)),  # ka
    "".join(chr(code) for code in (0x0915, 0x0947)),  # ke
    "".join(chr(code) for code in (0x0915, 0x0947, 0x20, 0x0932, 0x093F, 0x090F)),  # ke liye
)


def _spans(phrase_set: PhraseSet, tokens: Sequence[str]) -> list[tuple[int, int]]:
    """Where each listed phrase occurs in `tokens`: a list of (first word, one past the last word)."""
    found: list[tuple[int, int]] = []
    size = len(tokens)
    for position, token in enumerate(tokens):
        for phrase in phrase_set._by_first.get(token, ()):
            end = position + len(phrase)
            if end <= size and tuple(tokens[position:end]) == phrase:
                found.append((position, end))
    return found


def _mask(tokens: Sequence[str], spans: Iterable[tuple[int, int]]) -> tuple[str, ...]:
    masked = list(tokens)
    for start, end in spans:
        for position in range(start, end):
            masked[position] = _MASK
    return tuple(masked)


@cache
def _plain_no_words() -> frozenset[str]:
    lexicon_ = get_lexicon()
    words = {word for entry in _PLAIN_NO_WORDS for word in phrase_tokens(entry)}
    return frozenset(words & lexicon_.negations.single_words)


@cache
def _conditional_qualifiers() -> frozenset[tuple[str, ...]]:
    return frozenset(phrase_tokens(entry) for entry in _CONDITIONAL_QUALIFIER_WORDS)


def _reminder_names(reminder_text: str | None, lexicon_: CompiledLexicon) -> frozenset[str]:
    """The words of the reminder's spoken name that can name a medicine ("BP wali dawa" -> {"bp"})."""
    if reminder_text is None:
        return frozenset()
    if not isinstance(reminder_text, str):
        raise TypeError("classify() needs the reminder as text (a str) or None, not " + type(reminder_text).__name__)
    generic = lexicon_.qualifiers.words | lexicon_.medicine_words.words
    return frozenset(word for word in phrase_tokens(reminder_text) if word not in generic)


# ---------------------------------------------------------------------------
# One clause, described
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Clause:
    """What the lists find in ONE statement of the reply (a repeat request is masked out first)."""

    negated: bool  # a negation word: nahi, no, not, never ...
    take_verb: bool  # li, liya, le, lena, take, took, taken ...
    taken: bool  # a listed taking phrase ("le li", "goli li", "took it") that no negation belongs to
    forgot: bool  # "bhool gaya", "forgot"
    missed: bool  # "chhoot gaya", "missed"
    medicine: bool  # a medicine word: goli, dawai, tablet ...
    qualified: bool  # "X wali", "X ki goli": the statement says WHICH medicine
    other_medicine: bool  # ... and X is not a word of the reminder
    future: bool  # "lunga", "roz" ...
    other_time: bool  # "kal", "subah", "tab" ...
    descriptor: bool  # "peeli", "chhoti" ...
    activity: bool  # food, drink, money ...
    plain_no: bool  # nothing but a plain "no" and small fillers: "nahi", "abhi nahi", "not yet"
    yes_only: bool  # nothing but yes-words and small fillers: "haan", "ji", "theek hai"
    yes_strong: bool  # ... and at least one yes-word that is not also a filler ("ji" is both)


def _clause_facts(tokens: tuple[str, ...], lexicon_: CompiledLexicon, reminder_names: frozenset[str]) -> _Clause:
    repeat_spans = _spans(lexicon_.repeat, tokens)
    if repeat_spans:
        tokens = _mask(tokens, repeat_spans)  # the "nahi" of "samajh nahi aaya" is not a negation
    medicine_starts = {start for start, _ in _spans(lexicon_.medicine_words, tokens)}
    medicine_words = lexicon_.medicine_words.words

    qualified = False
    other_medicine = False
    conditional = _conditional_qualifiers()
    for start, end in _spans(lexicon_.qualifiers, tokens):
        if tuple(tokens[start:end]) in conditional and end not in medicine_starts:
            continue  # "khane ke baad": ke is an everyday word here, not a qualifier
        qualified = True
        name = tokens[start - 1] if start > 0 else None
        if name is None:
            other_medicine = True  # "wali le li": which one? it cannot be matched to the reminder
        elif name in medicine_words or name in reminder_names:
            continue  # "goli wali" (any medicine), or "BP wali" on the BP reminder
        else:
            other_medicine = True  # "sugar wali" on the BP reminder

    # A taking phrase that starts with a take verb and has a negation right before it belongs to that
    # negation: "i havent taken it", "nahi le li" say NOT taken. Any other taking phrase in the same
    # statement is a positive claim: "nahi maine li" and "no i took it" ("no, I did take it").
    negation_positions = {start for start, _ in _spans(lexicon_.negations, tokens)}
    take_verb_words = lexicon_.take_verbs.single_words
    taken = any(
        not (start - 1 in negation_positions and tokens[start] in take_verb_words)
        for start, _ in _spans(lexicon_.taken, tokens)
    )

    words = set(tokens)
    yes_words = lexicon_.affirmative.single_words
    fillers = lexicon_.no_fillers.single_words
    plain_no_words = _plain_no_words()
    yes_only = bool(words) and words <= (yes_words | fillers) and bool(words & yes_words)
    return _Clause(
        negated=bool(negation_positions),
        take_verb=lexicon_.take_verbs.matches(tokens),
        taken=taken,
        forgot=lexicon_.forgot.matches(tokens),
        missed=lexicon_.missed.matches(tokens),
        medicine=bool(medicine_starts),
        qualified=qualified,
        other_medicine=other_medicine,
        future=lexicon_.future.matches(tokens),
        other_time=lexicon_.other_time.matches(tokens),
        descriptor=lexicon_.descriptors.matches(tokens),
        activity=lexicon_.other_activity.matches(tokens),
        plain_no=bool(words) and words <= (plain_no_words | fillers) and bool(words & plain_no_words),
        yes_only=yes_only,
        yes_strong=yes_only and bool(words & (yes_words - fillers)),
    )


# ---------------------------------------------------------------------------
# The rules that need more than one line
# ---------------------------------------------------------------------------
def _conflict(clauses: Sequence[_Clause]) -> bool:
    """R3: the reply says "taken" and "not taken" at once."""
    for clause in clauses:
        # "le li nahi li" (no comma typed): taken AND not taken in one statement.
        if clause.taken and clause.negated:
            return True
        # "bhool gaya li": forgotten AND taken in one statement (lexicon.py, section 7). With a
        # negation it is the clear "nahi li ... bhool gaya", which R4 accepts.
        if (clause.forgot or clause.missed) and (clause.take_verb or clause.taken) and not clause.negated:
            return True
    # One clause says taken and a DIFFERENT clause says not taken ("le li, nahi li"; two medicines
    # with opposite answers).
    taken_at = {i for i, clause in enumerate(clauses) if clause.taken and not clause.negated}
    not_taken_at = {i for i, clause in enumerate(clauses) if clause.negated or clause.forgot or clause.missed}
    if taken_at and not_taken_at and len(taken_at | not_taken_at) > 1:
        return True
    # A plain yes next to a plain no: "haan, nahi" / "yes, no".
    return any(clause.yes_strong for clause in clauses) and any(clause.plain_no for clause in clauses)


def _stops_not_taken(clause: _Clause) -> bool:
    """Words that make a "nahi li" about something else: another day, another medicine, food ..."""
    return clause.future or clause.other_time or clause.descriptor or clause.other_medicine or (clause.activity and not clause.medicine)


def _clear_not_taken(clause: _Clause) -> bool:
    """R4, one clause: a statement that clearly says the medicine was not taken."""
    if clause.plain_no:
        return True  # "nahi", "no", "abhi nahi", "ji nahi", "not yet"
    if _stops_not_taken(clause):
        return False
    if clause.negated and clause.take_verb:
        return True  # "nahi li", "maine dawai nahi li", "I havent taken it"
    if clause.forgot and not clause.negated and not clause.take_verb:
        return True  # "bhool gaya"
    # "chhoot gaya" can be about anything, so it counts only next to a medicine word or a qualifier
    return clause.missed and (clause.medicine or clause.qualified) and not clause.negated and not clause.take_verb


def _stops_taken(clause: _Clause) -> bool:
    """R7, one clause: words that make a taking phrase unusable as a report for THIS dose."""
    if clause.future or clause.other_time or clause.descriptor or clause.other_medicine:
        return True
    # "chai le li": food or money next to a BARE taking phrase. "khane ke baad goli le li" names the
    # medicine, so it is not stopped.
    return clause.activity and clause.taken and not clause.medicine


# ---------------------------------------------------------------------------
# The classifier
# ---------------------------------------------------------------------------
def classify(text: str, reminder_text: str | None = None) -> Classification:
    """Decide what a typed reply means. Returns the label and the id of the rule that decided.

    text           what the elder typed (any text; a str is required)
    reminder_text  the spoken name of the medicine being asked about, for example "BP wali dawa".
                   A reply that names another medicine ("sugar wali le li") is then asked again.
                   If it is None or empty, no medicine name can be confirmed, so a reply that names
                   one is asked again (the safe direction). A reply that names none is not affected.

    Never raises for odd text, never reads anything but its two arguments. See the block above for
    the ladder and why its order is the safety design.
    """
    prepared = prepare(text)  # raises TypeError for a value that is not text
    lexicon_ = get_lexicon()
    reminder_names = _reminder_names(reminder_text, lexicon_)

    # R1: help, danger, unwell. Searched in the whole reply, even when negated ("madad nahi chahiye").
    if lexicon_.find("help", prepared):
        return _result("R1_help")
    # R2: a question is never a report ("Maine BP wali goli li kya?"). Some speech recognisers
    # return no question mark, so the question WORDS are searched too.
    if prepared.has_question_mark or lexicon_.find("question", prepared):
        return _result("R2_question")

    # Words searched in the whole reply, joining words included.
    unsure = bool(lexicon_.find("unsure", prepared))
    extra_dose = bool(lexicon_.find("extra_dose", prepared))
    repeat = bool(lexicon_.find("repeat", prepared))
    clauses = [_clause_facts(tokens, lexicon_, reminder_names) for tokens in prepared.clauses]

    if _conflict(clauses):
        return _result("R3_conflict")
    # R4 is skipped when the reply is unsure, names an extra dose or also asks to hear it again:
    # a final "not taken" must not be recorded from such a reply.
    if not (unsure or extra_dose or repeat) and any(_clear_not_taken(clause) for clause in clauses):
        return _result("R4_not_taken")
    # R5 is checked before the extra-dose words of R7: "phir bolo" contains "phir".
    if repeat:
        return _result("R5_repeat")
    # R6: a negation, forgot or missed phrase that R4 did not accept ("nahi pata").
    if any(clause.negated or clause.forgot or clause.missed for clause in clauses):
        return _result("R6_negation_other")
    if unsure or extra_dose or any(_stops_taken(clause) for clause in clauses):
        return _result("R7_other_time_or_dose")
    if any(clause.taken for clause in clauses):
        return _result("R8_taken")
    # R9: only yes-words. "haan" can mean "yes, I hear you", so it is never a report.
    if clauses and all(clause.yes_only for clause in clauses):
        return _result("R9_ambiguous_yes")
    return _result("R10_no_match")
