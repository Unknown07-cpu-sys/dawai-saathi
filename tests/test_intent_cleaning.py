"""Milestone 4, Stage 1: cleaning and clause splitting of typed elder replies.

These tests need no database and no web server. They check app/services/intent.py:
  - the Unicode cleaning (capitals, punctuation, Devanagari signs, invisible characters)
  - the clause splitting (what counts as "one statement")
  - the phrase finder (PhraseSet)
  - speed and robustness on very long or very strange text

Invisible and unusual characters are written with chr() so that this file stays readable
and an editor cannot silently drop them.
"""

import dataclasses
import random
import re
import time
import unicodedata

import pytest

from app.services import intent
from app.services.intent import PhraseSet, contains_phrase, prepare

ZWJ = chr(0x200D)  # zero-width joiner
ZWNJ = chr(0x200C)  # zero-width non-joiner
LRM = chr(0x200E)  # left-to-right mark
RLM = chr(0x200F)  # right-to-left mark
BOM = chr(0xFEFF)  # byte-order mark
SOFT_HYPHEN = chr(0x00AD)
NUKTA = chr(0x093C)
CANDRABINDU = chr(0x0901)
ANUSVARA = chr(0x0902)
EMOJI_SELECTOR = chr(0xFE0F)
ARABIC_QUESTION_MARK = chr(0x061F)
FULLWIDTH_QUESTION_MARK = chr(0xFF1F)
DANDA = chr(0x0964)
DOUBLE_DANDA = chr(0x0965)


def words(text: str) -> tuple[str, ...]:
    return prepare(text).tokens


def clauses(text: str) -> tuple[tuple[str, ...], ...]:
    return prepare(text).clauses


# ---------------------------------------------------------------------------
# Plain cleaning
# ---------------------------------------------------------------------------
def test_capitals_and_extra_spaces_do_not_matter():
    assert clauses("  LE    Li  ") == (("le", "li"),)


def test_a_hyphen_or_a_slash_does_not_start_a_new_clause():
    assert clauses("le-li") == (("le", "li"),)
    assert clauses("haan/nahi") == (("han", "nahi"),)


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("don't", ("dont",)),
        ("I'M", ("im",)),
        ("haven" + chr(0x2019) + "t", ("havent",)),  # a curly apostrophe
        ("don" + chr(0x00B4) + "t", ("dont",)),  # an acute accent used as an apostrophe
        ("did" + chr(0xFF07) + "nt", ("didnt",)),  # a full-width apostrophe
    ],
)
def test_apostrophes_are_deleted_not_turned_into_spaces(typed, expected):
    assert words(typed) == expected


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("nahiii", ("nahi",)),
        ("NAHIIIII", ("nahi",)),
        ("haan", ("han",)),
        ("haaaan", ("han",)),
        ("helppp", ("help",)),
        ("112", ("112",)),  # numbers are not squeezed
        ("1000", ("1000",)),
    ],
)
def test_repeated_latin_letters_are_squeezed(typed, expected):
    assert words(typed) == expected


@pytest.mark.parametrize(
    "typed, expected",
    [
        # the Hindi "chh" keeps its two h (revision 1c) ...
        ("chhoot", ("chhot",)),  # the oo is still squeezed
        ("chhut", ("chhut",)),
        ("chhoti", ("chhoti",)),
        ("chhutti", ("chhuti",)),  # the tt is still squeezed
        ("pichhle", ("pichhle",)),
        ("kuchh", ("kuchh",)),
        # ... a single "ch" stays "ch": the two spellings are different words
        ("chot", ("chot",)),
        ("choti", ("choti",)),
        ("chutti", ("chuti",)),
        ("pichle", ("pichle",)),
        ("kuch", ("kuch",)),
        # an expressive repetition is still squeezed (to the real spelling "chh")
        ("chhhhoot", ("chhot",)),
        ("CHHHOOOT", ("chhot",)),
        ("cchhoot", ("chhot",)),
        ("ccchhhoooot", ("chhot",)),
        ("chhhh", ("chh",)),
        # only a "c" gives the exception: every other repeated h is squeezed as before
        ("ahhh", ("ah",)),
        ("shhh", ("sh",)),
        ("hhh", ("h",)),
        ("thhank", ("thank",)),
        ("hhelp", ("help",)),
        ("nahhhi", ("nahi",)),
    ],
)
def test_chh_keeps_its_two_h_and_every_other_repetition_is_still_squeezed(typed, expected):
    assert words(typed) == expected


def test_chh_is_not_the_same_word_as_ch_but_an_expressive_chhhh_is_chh():
    assert words("chhoot") != words("chot")
    assert words("chhoti") != words("choti")
    assert words("chhhhoot") == words("chhoot")
    assert words("choooot") == words("chot")  # the long vowel is squeezed, so choot is chot


def test_chh_in_the_middle_of_a_phrase_and_next_to_other_letters():
    assert words("dawai chhoot gayi") == ("dawai", "chhot", "gayi")
    assert words("kuchhh nahiii") == ("kuchh", "nahi")
    assert words("chhee") == ("chhe",)  # the vowel is squeezed


def test_accents_and_full_width_letters_are_made_plain():
    assert words("l" + chr(0x00E9) + "li") == ("leli",)  # e with an acute accent
    assert words("L" + chr(0x00C9) + "LI") == ("leli",)
    assert words("".join(chr(c) for c in (0xFF2C, 0xFF45)) + chr(0x3000) + "".join(chr(c) for c in (0xFF2C, 0xFF49))) == ("le", "li")  # full-width letters, ideographic space
    assert words(chr(0x0130) + "ll") == ("il",)  # a capital I with a dot (Turkish keyboards)
    assert words(chr(0xFB01) + "ne") == ("fine",)  # the "fi" ligature


def test_numbers_stay_words():
    assert words("call 112 now") == ("cal", "112", "now")


# ---------------------------------------------------------------------------
# Devanagari
# ---------------------------------------------------------------------------
NAHIN = "नहीं"  # the Hindi "no", four code points


def test_a_devanagari_word_is_never_cut_at_its_vowel_signs():
    assert words(NAHIN) == (NAHIN,)
    assert words("मुझे समझ नहीं आया") == ("मुझे", "समझ", NAHIN, "आया")


def test_documents_why_the_w_regular_expression_is_not_used():
    # If this ever stops being true the comment in intent.py can be revisited.
    assert re.findall(r"\w+", NAHIN) != [NAHIN]


FOLD_LETTERS = "जफखडढ"  # ja, pha, kha, dda, ddha: the only letters whose nukta is ignored
ONE_PIECE_OF_FOLD_LETTERS = {  # the single code points Unicode splits into letter + nukta
    0x0959: "ख",
    0x095B: "ज",
    0x095C: "ड",
    0x095D: "ढ",
    0x095E: "फ",
}
KEPT_NUKTA_LETTERS = {0x0958: "क", 0x095A: "ग", 0x095F: "य"}  # ka, ga, ya: the nukta is NOT ignored


@pytest.mark.parametrize("letter", list(FOLD_LETTERS))
def test_the_nukta_is_ignored_after_the_five_letters_where_both_spellings_are_in_use(letter):
    assert words(letter + NUKTA) == words(letter)


@pytest.mark.parametrize(("code", "letter"), sorted(ONE_PIECE_OF_FOLD_LETTERS.items()))
def test_the_one_piece_form_of_those_letters_is_the_plain_letter(code, letter):
    assert words(chr(code)) == words(letter)


@pytest.mark.parametrize(("code", "letter"), sorted(KEPT_NUKTA_LETTERS.items()))
def test_the_nukta_is_kept_after_every_other_letter(code, letter):
    """Reviewer's rule: do not strip the nukta indiscriminately. Only the five letters above are folded."""
    assert words(chr(code)) == (letter + NUKTA,)
    assert words(letter + NUKTA) == (letter + NUKTA,)
    assert words(chr(code)) != words(letter)


def test_the_nukta_is_kept_after_a_letter_that_was_never_folded_in_a_whole_word():
    assert words("क" + NUKTA + "ीमत") != words("कीमत")  # a ka with a nukta is not a plain ka
    assert words(chr(0x095B) + "रूर") == words("जरूर")  # but ja with a nukta is a plain ja


def test_the_approved_dhadkan_examples_are_one_word_however_they_are_typed():
    plain = words("धडकन")
    assert words("धड" + NUKTA + "कन") == plain  # letter + separate nukta
    assert words("ध" + chr(0x095C) + "कन") == plain  # the one-piece code point
    assert words("धड़कन तेज है") == words("धडकन तेज है")


def test_the_two_dots_of_the_hindi_yes_are_the_same():
    with_moon_dot = "ह" + chr(0x093E) + CANDRABINDU  # हाँ
    with_plain_dot = "ह" + chr(0x093E) + ANUSVARA  # हां
    assert words(with_moon_dot) == words(with_plain_dot) == ("हां",)


@pytest.mark.parametrize("form", ["NFC", "NFD", "NFKC", "NFKD"])
def test_the_unicode_form_of_the_text_does_not_matter(form):
    text = "मैंने दवा ले ली, नहीं ली। क़ज़ ड़"
    assert clauses(unicodedata.normalize(form, text)) == clauses(text)


@pytest.mark.parametrize("invisible", [ZWJ, ZWNJ, LRM, RLM, BOM, SOFT_HYPHEN, EMOJI_SELECTOR])
def test_invisible_characters_inside_a_word_are_deleted_not_used_as_spaces(invisible):
    assert words("न" + invisible + "हीं") == (NAHIN,)
    assert words("na" + invisible + "hi") == ("nahi",)


def test_invisible_characters_next_to_a_space_change_nothing():
    assert words("ले " + ZWJ + "ली") == ("ले", "ली")
    assert words(BOM + "le li" + LRM) == ("le", "li")


def test_the_danda_ends_a_clause():
    assert clauses("ले ली" + DANDA + "नहीं ली") == (("ले", "ली"), (NAHIN, "ली"))
    assert clauses("ले ली" + DOUBLE_DANDA + "नहीं ली") == (("ले", "ली"), (NAHIN, "ली"))
    assert clauses("नहीं ली" + DANDA) == ((NAHIN, "ली"),)  # nothing empty is left behind


def test_scripts_can_be_mixed_in_one_reply():
    assert words("le ली") == ("le", "ली")


def test_a_loose_vowel_sign_with_no_letter_before_it_is_dropped():
    assert words(" " + chr(0x093E) + " ") == ()


def test_devanagari_digits_become_ascii_digits():
    assert words("१२") == ("12",)
    assert words("११२") == ("112",)
    assert words("१०८") == ("108",)
    assert words("11" + chr(0x0968)) == ("112",)  # mixed digits are fine


def test_every_kind_of_digit_becomes_the_ascii_digit():
    arabic_indic = "".join(chr(0x0660 + n) for n in range(10))
    extended_arabic_indic = "".join(chr(0x06F0 + n) for n in range(10))
    devanagari = "".join(chr(0x0966 + n) for n in range(10))
    full_width = "".join(chr(0xFF10 + n) for n in range(10))
    for digits in (arabic_indic, extended_arabic_indic, devanagari, full_width):
        assert words(digits) == ("0123456789",)


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("5goli", ("5", "goli")),
        ("2goli le li", ("2", "goli", "le", "li")),
        ("goli2", ("goli", "2")),
        ("goli5tablet", ("goli", "5", "tablet")),
        ("a1b2", ("a", "1", "b", "2")),
        ("b12", ("b", "12")),
        ("108mg", ("108", "mg")),  # a known cost: 108 is a help word (see the Stage 1 report)
        ("10mg", ("10", "mg")),
        ("1000mg", ("1000", "mg")),
        ("12ghante", ("12", "ghante")),
        # across scripts
        ("5\u0917\u094b\u0932\u0940", ("5", "\u0917\u094b\u0932\u0940")),  # 5 + the Devanagari word goli
        ("\u0969\u0917\u094b\u0932\u0940", ("3", "\u0917\u094b\u0932\u0940")),  # a Devanagari 3 + the Devanagari word goli
        ("\u0968goli", ("2", "goli")),  # a Devanagari 2 + a Latin word
        ("2\u0917\u094b\u0932\u0940 le li", ("2", "\u0917\u094b\u0932\u0940", "le", "li")),
        ("\u0917\u094b\u0932\u09405", ("\u0917\u094b\u0932\u0940", "5")),  # a Devanagari word + 5
        # full-width digits and letters are made plain first, then split
        (chr(0xFF12) + "goli", ("2", "goli")),
    ],
)
def test_a_number_typed_against_a_letter_is_two_words(typed, expected):
    assert words(typed) == expected


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("5", ("5",)),
        ("112", ("112",)),
        ("1000", ("1000",)),
        ("5 goli", ("5", "goli")),
        ("goli", ("goli",)),
        ("\u0917\u094b\u0932\u0940", ("\u0917\u094b\u0932\u0940",)),
        ("\u0928\u0939\u0940\u0902", ("\u0928\u0939\u0940\u0902",)),  # a word with vowel signs is never cut
    ],
)
def test_a_pure_number_and_a_pure_word_are_never_cut(typed, expected):
    assert words(typed) == expected


def test_digits_in_the_middle_of_a_word_split_it_in_three_and_the_pieces_are_squeezed_separately():
    assert words("goooli22tabbblet") == ("goli", "22", "tablet")
    assert words("5gooolii") == ("5", "goli")


# ---------------------------------------------------------------------------
# Spaces, control characters, symbols, nothing at all
# ---------------------------------------------------------------------------
def test_tabs_new_lines_and_nul_are_spaces():
    assert clauses("le\tli") == (("le", "li"),)
    assert clauses("le\nli") == (("le", "li"),)  # a new line is a space, not a clause border
    assert clauses("le" + chr(0) + "li") == (("le", "li"),)


@pytest.mark.parametrize("text", ["", " ", "   \t\n ", "👍", "👍🏽", "👍" + EMOJI_SELECTOR, "?!", "...", ",,,;;;", "—", "( )"])
def test_a_reply_without_any_word_has_no_clauses(text):
    assert prepare(text).clauses == ()
    assert prepare(text).tokens == ()


def test_a_symbol_between_words_is_a_space():
    assert clauses("le 👍 li") == (("le", "li"),)
    assert clauses("le@li") == (("le", "li"),)


def test_the_original_text_is_kept_exactly():
    typed = "  Le LI!!  " + ZWJ
    assert prepare(typed).original == typed


def test_the_result_cannot_be_changed():
    result = prepare("le li")
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.original = "other"  # type: ignore[misc]


@pytest.mark.parametrize("bad", [None, 5, b"le li", ["le", "li"]])
def test_only_text_is_accepted(bad):
    with pytest.raises(TypeError):
        prepare(bad)


# ---------------------------------------------------------------------------
# Clauses
# ---------------------------------------------------------------------------
TWO_STATEMENTS = (("le", "li"), ("nahi", "li"))


@pytest.mark.parametrize(
    "typed",
    [
        "le li, nahi li",
        "le li; nahi li",
        "le li: nahi li",
        "le li. nahi li",
        "le li! nahi li",
        "le li? nahi li",
        "le li | nahi li",
        "le li" + chr(0x060C) + " nahi li",  # Arabic comma
        "le li" + chr(0x061B) + " nahi li",  # Arabic semicolon
        "le li" + ARABIC_QUESTION_MARK + " nahi li",
        "le li" + chr(0xFF0C) + "nahi li",  # full-width comma
        "le li aur nahi li",
        "le li par nahi li",
        "le li lekin nahi li",
        "le li magar nahi li",
        "le li but nahi li",
        "le li and nahi li",
        "le li or nahi li",
        "le li ya nahi li",
        "LE LI AUR NAHI LI",
    ],
)
def test_two_statements_become_two_clauses(typed):
    assert clauses(typed) == TWO_STATEMENTS


@pytest.mark.parametrize(
    "typed",
    ["ले ली, नहीं ली", "ले ली और नहीं ली", "ले ली पर नहीं ली", "ले ली लेकिन नहीं ली", "ले ली या नहीं ली"],
)
def test_devanagari_joining_words_split_clauses_too(typed):
    assert clauses(typed) == (("ले", "ली"), (NAHIN, "ली"))


def test_a_joining_word_is_not_part_of_any_clause():
    assert "aur" not in prepare("le li aur nahi li").tokens


def test_a_joining_word_at_the_edges_leaves_no_empty_clause():
    assert clauses("aur le li aur") == (("le", "li"),)
    assert clauses("but") == ()
    assert clauses("le li , , ; aur aur nahi li") == TWO_STATEMENTS


def test_a_joining_word_inside_a_longer_word_does_not_split_it():
    assert clauses("aurat parso andar") == (("aurat", "parso", "andar"),)
    assert clauses("orange android") == (("orange", "android"),)


def test_the_text_of_a_clause_keeps_its_order():
    assert clauses("maine dawai le li, abhi nahi") == (("maine", "dawai", "le", "li"), ("abhi", "nahi"))


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("kya maine li?", True),
        ("kya maine li" + FULLWIDTH_QUESTION_MARK, True),
        ("kya maine li" + ARABIC_QUESTION_MARK, True),
        ("kya maine li", False),
        ("le li!", False),
        ("?", True),
    ],
)
def test_a_question_mark_is_noticed(typed, expected):
    assert prepare(typed).has_question_mark is expected


def test_the_tokens_are_all_clauses_in_order():
    assert prepare("le li, nahi li").tokens == ("le", "li", "nahi", "li")


# ---------------------------------------------------------------------------
# The same reply typed in different ways gives the same result
# ---------------------------------------------------------------------------
BASES = [
    "Le li",
    "maine dawai le li",
    "Abhi nahi",
    "nahi li",
    "haan, le li",
    "Dobara batao",
    "Mujhe samajh nahi aaya",
    "bachao",
    "chakkar aa raha hai",
    "I haven't taken it",
    "not feeling well",
    "Maine BP wali goli li kya?",
    "ले ली",
    "नहीं ली।",
    "हाँ",
    "दोबारा बताओ",
    "मुझे समझ नहीं आया",
    "मदद करो",
    "ठीक है",
    "ले ली, नहीं ली",
    # added with the reviewed word lists
    "ठीक नही",
    "नही ली",
    "११२ बुलाओ",
    "धड़कन तेज है",
    "साँस नहीं आ रही",
    "ek aur goli le li",
    "pata nahi li ya nahi",
    "theek nhi",
]


def _fullwidth(text: str) -> str:
    return "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in text)


VARIANTS = {
    "upper case": lambda t: t.upper(),
    "extra spaces": lambda t: "   " + "    ".join(t.split(" ")) + "   ",
    "trailing marks": lambda t: t + "!!!   ",
    "leading marks": lambda t: "...  " + t,
    "NFD": lambda t: unicodedata.normalize("NFD", t),
    "NFKC": lambda t: unicodedata.normalize("NFKC", t),
    "NFKD": lambda t: unicodedata.normalize("NFKD", t),
    "joiners between words": lambda t: t.replace(" ", " " + ZWJ),
    "byte-order mark and direction marks": lambda t: BOM + LRM + t + RLM,
    "full-width Latin letters": _fullwidth,
    "new lines instead of spaces": lambda t: t.replace(" ", "\n"),
    "tabs instead of spaces": lambda t: t.replace(" ", "\t"),
}


@pytest.mark.parametrize("base", BASES)
@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_the_same_reply_typed_differently_gives_the_same_clauses(base, variant):
    typed = VARIANTS[variant](base)
    assert prepare(typed).clauses == prepare(base).clauses


@pytest.mark.parametrize("base", BASES)
def test_cleaning_twice_changes_nothing(base):
    first = prepare(base).tokens
    assert prepare(" ".join(first)).tokens == first


# ---------------------------------------------------------------------------
# Speed and robustness
# ---------------------------------------------------------------------------
def _seconds(text: str) -> float:
    started = time.perf_counter()
    prepare(text)
    return time.perf_counter() - started


@pytest.mark.parametrize(
    "text",
    [
        "le li nahi li, haan " * 250,  # about 5,000 characters of ordinary text
        "le li nahi li, haan aur bachao " * 2000,
        "a" * 100_000,
        " " * 100_000,
        "नहीं" * 20_000,
        "," * 100_000,
        ZWJ * 100_000,
        "ab " * 30_000,
        "(" * 50_000,
    ],
    ids=["5k text", "60k text", "long run", "long spaces", "long devanagari", "long commas", "long joiners", "many words", "brackets"],
)
def test_very_long_text_is_cleaned_quickly(text):
    # The limit is generous (a slow laptop is fine). It only catches code that gets slower
    # and slower as the text grows, which would take minutes instead of milliseconds.
    assert _seconds(text) < 5.0


def test_finding_phrases_in_a_very_long_reply_is_quick():
    tokens = ("le", "li", "nahi", "haan") * 25_000
    phrases = PhraseSet([("le", "li"), ("nahi", "li"), ("bachao",), ("haan", "le", "li")])
    started = time.perf_counter()
    found = phrases.found_in(tokens)
    assert time.perf_counter() - started < 5.0
    # "nahi li" never occurs (every "nahi" is followed by "haan"), "bachao" never occurs
    assert found == (("haan", "le", "li"), ("le", "li"))


def _random_text(rng: random.Random) -> str:
    ranges = [
        (0x00, 0x7F), (0x80, 0xFF), (0x0100, 0x024F), (0x0300, 0x036F), (0x0600, 0x06FF),
        (0x0900, 0x097F), (0x2000, 0x206F), (0x3000, 0x303F), (0x4E00, 0x4E40),
        (0xD800, 0xDFFF),  # loose surrogates
        (0xE000, 0xE0FF), (0xFB00, 0xFB06), (0xFE00, 0xFE0F), (0xFF00, 0xFFEF), (0xFFFE, 0xFFFF),
        (0x1F300, 0x1F3FF), (0x1F600, 0x1F64F), (0xE0100, 0xE01EF),
    ]
    out = []
    for _ in range(rng.randint(0, 40)):
        low, high = rng.choice(ranges)
        out.append(chr(rng.randint(low, high)))
    return "".join(out)


def test_no_text_whatever_can_make_the_cleaning_fail():
    rng = random.Random(20261118)  # fixed seed: a failure can be repeated
    for _ in range(4000):
        text = _random_text(rng)
        result = prepare(text)
        for clause in result.clauses:
            assert clause, "a clause is never empty"
            for token in clause:
                assert token and not any(ch.isspace() for ch in token)
                assert unicodedata.category(token[0])[0] in "LN", ascii(token)
                assert all(unicodedata.category(ch)[0] in "LMN" for ch in token), ascii(token)
        assert result.original == text


# ---------------------------------------------------------------------------
# The phrase finder
# ---------------------------------------------------------------------------
def test_a_phrase_is_found_when_its_words_are_next_to_each_other_in_order():
    assert contains_phrase(["maine", "le", "li"], ("le", "li"))
    assert contains_phrase(["le", "li"], ("le", "li"))
    assert not contains_phrase(["li", "le"], ("le", "li"))  # wrong order
    assert not contains_phrase(["le", "maine", "li"], ("le", "li"))  # not next to each other


def test_a_phrase_of_three_words_is_not_found_when_its_words_are_in_another_order():
    """With two words the first word fixes the order. With three, the last two could be swapped."""
    phrase = ("took", "the", "medicine")
    assert contains_phrase(["i", "took", "the", "medicine"], phrase)
    assert not contains_phrase(["took", "medicine", "the"], phrase)
    assert not contains_phrase(["took", "medicine", "the", "x"], phrase)
    assert not contains_phrase(["the", "took", "medicine"], phrase)


def test_a_word_is_never_found_inside_a_longer_word():
    assert not contains_phrase(["bimari"], ("bimar",))
    assert not contains_phrase(["lia"], ("li",))
    assert contains_phrase(["bimar"], ("bimar",))


def test_an_empty_phrase_is_never_found():
    assert not contains_phrase(["le", "li"], ())
    assert not PhraseSet([()]).matches(["le"])
    assert len(PhraseSet([(), ("le",)])) == 1


def test_nothing_is_found_in_no_words():
    assert PhraseSet([("le",)]).found_in(()) == ()
    assert not PhraseSet([("le",)]).matches([])


def test_every_phrase_that_occurs_is_reported_once():
    phrases = PhraseSet([("le", "li"), ("li",), ("bachao",), ("le", "li", "nahi")])
    found = phrases.found_in(["le", "li", "le", "li", "nahi", "li"])
    assert found == (("le", "li"), ("le", "li", "nahi"), ("li",))


def test_phrases_that_overlap_are_both_found():
    phrases = PhraseSet([("a", "b"), ("b", "c")])
    assert phrases.found_in(["a", "b", "c"]) == (("a", "b"), ("b", "c"))


def test_a_phrase_that_runs_off_the_end_is_not_found():
    assert not PhraseSet([("le", "li")]).matches(["maine", "le"])


def test_the_words_of_a_phrase_set():
    phrases = PhraseSet([("le", "li"), ("nahi",), ("bachao",)])
    assert phrases.words == {"le", "li", "nahi", "bachao"}
    assert phrases.single_words == {"nahi", "bachao"}
    assert ("le", "li") in phrases
    assert ("li", "le") not in phrases
    assert len(phrases) == 3
    assert list(phrases) == [("bachao",), ("le", "li"), ("nahi",)]


def test_the_word_lists_are_cleaned_like_typed_text():
    # an entry and the same text typed in a different way give the same words
    assert intent.phrase_tokens("Nahiii!") == intent.phrase_tokens("nahi") == ("nahi",)
    assert intent.phrase_tokens("haan, ji") == ("han", "ji")  # no clause splitting for list entries
    assert intent.phrase_tokens("   ") == ()


def test_a_list_entry_with_no_words_is_refused(monkeypatch):
    from app.services import lexicon

    broken = dict(lexicon.CATEGORIES)
    broken["negations"] = ("nahi", "?!")
    monkeypatch.setattr(lexicon, "CATEGORIES", broken)
    intent.get_lexicon.cache_clear()
    try:
        with pytest.raises(intent.LexiconError) as problem:
            intent.get_lexicon()
        assert "negations" in str(problem.value)
        assert str(problem.value).isascii()  # safe to show on any console
    finally:
        monkeypatch.undo()
        intent.get_lexicon.cache_clear()


# ---------------------------------------------------------------------------
# The spellings of "nahi" (reviewer's list 2): one standard spelling before matching
# ---------------------------------------------------------------------------
@pytest.fixture
def fresh_caches():
    """Clear every cache that reads lexicon.py, before and after a test that changes lexicon.py."""

    def clear():
        intent.get_lexicon.cache_clear()
        intent._spelling_variants.cache_clear()
        intent._conjunction_tokens.cache_clear()

    clear()
    yield clear
    clear()


@pytest.mark.parametrize("spelling", ["nahi", "nahin", "nahee", "nhi", "nhin", "nehi", "NHI", "Nahiii!", "nahin."])
def test_every_latin_spelling_of_nahi_becomes_nahi(spelling):
    assert words(spelling) == ("nahi",)


@pytest.mark.parametrize("spelling", ["नहीं", "नही", "नहिं", "नहि", "नही।", "नहीँ"])
def test_every_devanagari_spelling_of_nahi_becomes_the_standard_one(spelling):
    assert words(spelling) == ("नहीं",)


def test_the_spellings_are_made_standard_inside_a_phrase_too():
    standard = words("theek nahi")
    for spelling in ("theek nhi", "theek nahin", "THEEK NAHEE", "theek nehi", "theek nhin"):
        assert words(spelling) == standard
    assert words("ठीक नही") == words("ठीक नहीं") == ("ठीक", "नहीं")
    assert words("समझ नही आया") == words("समझ नहीं आया")


def test_latin_and_devanagari_nahi_are_kept_apart():
    assert words("nahi") != words("नहीं")  # no transliteration between scripts


@pytest.mark.parametrize("other", ["nai", "na", "nahai", "नहा", "नाही", "नई", "न", "नहीं।।", "nahani"])
def test_a_word_that_only_looks_like_nahi_is_left_alone(other):
    """The table is exact. Near words are not guessed: "nahi" only ever comes from the listed spellings."""
    cleaned = words(other)
    if other in ("नहीं।।",):
        assert cleaned == ("नहीं",)
    else:
        assert cleaned != ("nahi",)
        assert cleaned != ("नहीं",)


def test_nahee_squeezes_to_nahe_so_nahe_is_nahi_too():
    """A side effect of squeezing doubled letters, accepted: "nahe" and "nahee" are one word."""
    assert words("nahe") == words("nahee") == ("nahi",)


def test_a_spelling_variant_changes_nothing_about_the_clause_borders():
    reply = prepare("nhi li, par nahin li")
    assert reply.clauses == (("nahi", "li"), ("nahi", "li"))
    assert reply.whole_tokens == ("nahi", "li", "par", "nahi", "li")


def test_a_variant_table_line_with_two_words_is_refused(monkeypatch, fresh_caches):
    from app.services import lexicon

    monkeypatch.setattr(lexicon, "SPELLING_VARIANTS", (("nahi", ("na hi",)),))
    fresh_caches()
    with pytest.raises(intent.LexiconError) as problem:
        intent.prepare("nahi")
    assert "spelling_variants" in str(problem.value)
    assert str(problem.value).isascii()


def test_a_standard_spelling_that_is_also_a_variant_is_refused(monkeypatch, fresh_caches):
    from app.services import lexicon

    monkeypatch.setattr(lexicon, "SPELLING_VARIANTS", (("nahi", ("nhi",)), ("nhi", ("nahin",))))
    fresh_caches()
    with pytest.raises(intent.LexiconError):
        intent.prepare("nahi")


def test_a_variant_listed_under_two_different_standard_spellings_is_refused(monkeypatch, fresh_caches):
    """Otherwise the later line would silently win. (Mixing the two scripts is the likely mistake.)"""
    from app.services import lexicon

    both = (("nahi", ("nhi", "\u0928\u0939\u0940")), ("\u0928\u0939\u0940\u0902", ("\u0928\u0939\u0940",)))
    monkeypatch.setattr(lexicon, "SPELLING_VARIANTS", both)
    fresh_caches()
    with pytest.raises(intent.LexiconError) as problem:
        intent.prepare("nahi")
    assert "two different standard spellings" in str(problem.value)
    assert str(problem.value).isascii()


def test_the_same_variant_listed_twice_under_the_same_standard_is_fine(monkeypatch, fresh_caches):
    from app.services import lexicon

    monkeypatch.setattr(lexicon, "SPELLING_VARIANTS", (("nahi", ("nhi", "nhi")), ("nahi", ("nhi",))))
    fresh_caches()
    assert intent.prepare("nhi").tokens == ("nahi",)


def test_every_listed_spelling_variant_is_really_a_different_spelling():
    """A table line that cleans to the standard word itself would be dead weight."""
    from app.services import lexicon

    for standard, variants in lexicon.SPELLING_VARIANTS:
        standard_word = intent._split_words(intent._normalize(standard))
        assert len(standard_word) == 1, standard
        for variant in variants:
            variant_word = intent._split_words(intent._normalize(variant))
            assert len(variant_word) == 1, variant
            assert variant_word != standard_word, variant


# ---------------------------------------------------------------------------
# Chandrabindu, anusvara and vowel signs (Appendix D of the reviewed sheet)
# ---------------------------------------------------------------------------
def test_the_dot_of_the_word_for_breath_is_never_deleted():
    breath_with_moon_dot = "सा" + CANDRABINDU + "स"  # saans, typed with a chandrabindu
    breath_with_dot = "सा" + ANUSVARA + "स"
    assert words(breath_with_moon_dot) == words(breath_with_dot) == ("सांस",)
    assert words("सास") == ("सास",)  # mother-in-law
    assert words("सास") != words(breath_with_dot)


def test_where_and_said_stay_different_words():
    where_with_moon_dot = "कहा" + CANDRABINDU
    where_with_dot = "कहा" + ANUSVARA
    assert words(where_with_moon_dot) == words(where_with_dot) == ("कहां",)
    assert words("कहा") == ("कहा",)
    assert words("कहा") != words(where_with_dot)


MATRA_PAIRS = [
    ("पिता", "पीता"),  # short i / long ii
    ("दिन", "दीन"),
    ("कुल", "कूल"),  # short u / long uu
    ("सुना", "सूना"),
    ("अब", "आब"),  # a / aa
    ("कल", "काल"),
    ("कम", "काम"),
    ("मर", "मार"),
    ("ले", "लै"),  # e / ai
    ("को", "कौ"),  # o / au
]


@pytest.mark.parametrize(("first", "second"), MATRA_PAIRS)
def test_vowel_signs_and_vowels_are_never_merged(first, second):
    assert words(first) != words(second)


def test_the_two_a_vowels_are_not_merged_even_at_the_start_of_a_word():
    assert words("अ") != words("आ")
    assert words("इ") != words("ई")
    assert words("उ") != words("ऊ")


# ---------------------------------------------------------------------------
# The whole-reply view (joining words kept) and CompiledLexicon.find()
# ---------------------------------------------------------------------------
def test_whole_tokens_keep_the_joining_words_that_clauses_drop():
    reply = prepare("ek aur goli le li")
    assert reply.clauses == (("ek",), ("goli", "le", "li"))
    assert reply.whole_tokens == ("ek", "aur", "goli", "le", "li")
    assert reply.tokens == ("ek", "goli", "le", "li")


def test_whole_tokens_ignore_punctuation_and_use_the_same_cleaning():
    assert prepare("Le li, NAHI li!").whole_tokens == ("le", "li", "nahi", "li")
    assert prepare("मैंने नही ली।").whole_tokens == ("मैंने", "नहीं", "ली")
    assert prepare("").whole_tokens == ()
    assert prepare("   ").whole_tokens == ()
    assert prepare("aur").whole_tokens == ("aur",)
    assert prepare("aur").clauses == ()


def test_whole_tokens_are_part_of_the_unchangeable_result():
    reply = prepare("le li")
    with pytest.raises(dataclasses.FrozenInstanceError):
        reply.whole_tokens = ()  # type: ignore[misc]


def test_find_searches_the_whole_reply_for_the_whole_reply_lists():
    lexicon = intent.get_lexicon()
    reply = prepare("ek aur goli le li")
    assert lexicon.find("extra_dose", reply) == (("ek", "aur"),)
    assert lexicon.find("question", prepare("maine li ya nahi")) == (("ya", "nahi"),)
    assert lexicon.find("help", prepare("chakkar aa raha hai par le li")) != ()
    assert lexicon.find("unsure", prepare("shayad le li")) == (("shayad",),)


def test_find_searches_clause_by_clause_for_every_other_list():
    lexicon = intent.get_lexicon()
    assert lexicon.find("taken", prepare("maine aur li")) == ()  # "aur" cuts "maine li" in two
    assert lexicon.find("taken", prepare("maine li")) == (("maine", "li"),)
    assert lexicon.find("take_verbs", prepare("le par li")) == (("le",), ("li",))


@pytest.mark.parametrize(
    "text",
    ["maine, li", "maine. li", "maine; li", "maine par li", "le, li", "le। li", "goli, li", "goli par li", "goli. li", "goli aur li"],
)
def test_a_clause_list_never_finds_a_phrase_that_runs_across_two_statements(text):
    """The two words are next to each other in the typed text, but a comma, a full stop or a joining
    word stands between them, so "maine li" or "goli li" is NOT found. (A whole-reply list is different.)"""
    lexicon = intent.get_lexicon()
    reply = prepare(text)
    assert lexicon.find("taken", reply) == ()
    # the words themselves are still all there in the whole-reply view
    assert reply.whole_tokens[0] in ("maine", "le", "goli") and reply.whole_tokens[-1] == "li"


def test_the_whole_reply_view_does_cross_a_comma_for_the_whole_reply_lists():
    """The reverse: "ek, aur goli" still holds the phrase "ek aur" for the extra-dose list (comma ignored)."""
    lexicon = intent.get_lexicon()
    assert lexicon.find("extra_dose", prepare("ek, aur goli le li")) == (("ek", "aur"),)
    assert lexicon.find("taken", prepare("ek, aur goli le li")) == (("le", "li"),)


def test_find_reports_each_phrase_once_and_in_a_fixed_order():
    lexicon = intent.get_lexicon()
    reply = prepare("le li, par le li, nahi li")
    found = lexicon.find("taken", reply)
    assert found == (("le", "li"),)
    assert lexicon.find("negations", reply) == (("nahi",),)


def test_find_refuses_a_name_that_is_not_a_searchable_list():
    lexicon = intent.get_lexicon()
    for name in ("conjunctions", "nonsense", "", "taken_bare"):
        with pytest.raises(ValueError):
            lexicon.find(name, prepare("le li"))


def test_a_joining_word_inside_an_entry_of_a_clause_list_is_refused(monkeypatch, fresh_caches):
    from app.services import lexicon

    broken = dict(lexicon.CATEGORIES)
    broken["forgot"] = tuple(lexicon.CATEGORIES["forgot"]) + ("bhool gaya aur",)
    monkeypatch.setattr(lexicon, "CATEGORIES", broken)
    fresh_caches()
    with pytest.raises(intent.LexiconError) as problem:
        intent.get_lexicon()
    message = str(problem.value)
    assert "forgot" in message and "joining" in message
    assert message.isascii()


def test_a_joining_word_inside_an_entry_of_a_whole_reply_list_is_fine():
    lexicon = intent.get_lexicon()
    assert ("ya", "nahi") in lexicon.question
    assert ("ek", "aur") in lexicon.extra_dose


def test_a_whole_reply_name_that_is_not_a_list_is_refused(monkeypatch, fresh_caches):
    from app.services import lexicon

    real = frozenset(lexicon.WHOLE_REPLY_LISTS)
    for bad in ("nonsense", "conjunctions"):
        # keep the four real lists, so the ONLY thing wrong is the extra name
        monkeypatch.setattr(lexicon, "WHOLE_REPLY_LISTS", real | {bad})
        fresh_caches()
        with pytest.raises(intent.LexiconError) as problem:
            intent.get_lexicon()
        message = str(problem.value)
        assert "WHOLE_REPLY_LISTS" in message and bad in message
        assert message.isascii()
