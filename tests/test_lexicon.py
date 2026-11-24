"""Milestone 4, Stage 1: the Hindi and English word lists (app/services/lexicon.py).

These tests do NOT decide what an elder meant (that is Stage 2). They protect the lists:
  - the files can be read on any Windows or Linux computer (encoding guard)
  - no list has a duplicate, a typo-shaped entry or a half-broken Devanagari entry
  - the lists do not contradict each other in ways that would make a later rule unsafe
  - the words in the approved plan ("le li", "nahi", "dobara batao" ...) are present
  - sentences that must NEVER be read as "taken" really are not found in the TAKEN list

Some tests list exact words on purpose: when a reviewer changes a list, the matching test says
that a person decided it, not an accident.
"""

import collections
import itertools
import pathlib
import unicodedata

import pytest

from app.services import intent, lexicon
from app.services.intent import CompiledLexicon, PhraseSet, get_lexicon, phrase_tokens, prepare

APP_SERVICES = pathlib.Path(intent.__file__).resolve().parent
LEXICON_FILE = pathlib.Path(lexicon.__file__).resolve()
INTENT_FILE = pathlib.Path(intent.__file__).resolve()

NAMES = list(lexicon.CATEGORIES)
LX = get_lexicon()

NUKTA = chr(0x093C)
CANDRABINDU = chr(0x0901)


def lists():
    return {name: getattr(LX, name) for name in NAMES}


def tokens_of(text: str) -> tuple[str, ...]:
    return prepare(text).tokens


def has_sub_phrase(small: tuple[str, ...], big: tuple[str, ...]) -> bool:
    return any(big[i : i + len(small)] == small for i in range(len(big) - len(small) + 1))


# ---------------------------------------------------------------------------
# Encoding guard (the Windows risk: a non-UTF-8 code page cannot hold Devanagari)
# ---------------------------------------------------------------------------
def test_intent_py_is_plain_ascii():
    text = INTENT_FILE.read_bytes().decode("ascii")  # raises if any byte is above 127
    assert text.strip()


def test_lexicon_py_is_valid_utf8_without_a_byte_order_mark():
    raw = LEXICON_FILE.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "lexicon.py must not start with a byte-order mark"
    text = raw.decode("utf-8")  # strict: raises on any invalid byte
    assert any("ऀ" <= ch <= "ॿ" for ch in text), "no Devanagari found: was the file saved in another encoding?"


def test_lexicon_py_shows_no_sign_of_a_wrong_encoding():
    text = LEXICON_FILE.read_bytes().decode("utf-8")
    assert chr(0xFFFD) not in text, "a replacement character means a byte was lost"
    # Devanagari read with the wrong code page turns into text like "a`~" with these lead characters.
    for marker in (chr(0x00E0) + chr(0x00A4), chr(0x00E0) + chr(0x00A5), chr(0x00C3), chr(0x00E2) + chr(0x20AC)):
        assert marker not in text, f"mojibake marker {ascii(marker)} found"
    invisible = sorted({hex(ord(ch)) for ch in text if unicodedata.category(ch) == "Cf"})
    assert not invisible, f"invisible characters in lexicon.py: {invisible}"


def test_every_listed_devanagari_character_is_in_the_devanagari_block():
    for name, entries in lexicon.CATEGORIES.items():
        for entry in entries:
            for ch in entry:
                assert ch == " " or ch.isascii() or "ऀ" <= ch <= "ॿ", (name, ascii(entry), hex(ord(ch)))


# ---------------------------------------------------------------------------
# Shape of the raw lists
# ---------------------------------------------------------------------------
def test_the_category_names_are_exactly_the_compiled_fields():
    import dataclasses

    assert [f.name for f in dataclasses.fields(CompiledLexicon)] == NAMES
    assert set(lexicon.CATEGORIES) == set(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_a_list_is_a_tuple_of_clean_looking_text(name):
    entries = lexicon.CATEGORIES[name]
    assert isinstance(entries, tuple) and entries
    for entry in entries:
        assert isinstance(entry, str) and entry, (name, entry)
        assert entry == entry.strip(), f"{name}: {entry!r} has spaces at an edge"
        assert "  " not in entry, f"{name}: {entry!r} has a double space"
        assert not any(unicodedata.category(ch) in ("Cf", "Cc") for ch in entry), (name, ascii(entry))


@pytest.mark.parametrize("name", NAMES)
def test_latin_entries_are_small_letters_and_numbers_only(name):
    for entry in lexicon.CATEGORIES[name]:
        if entry.isascii():
            assert all(part.isalnum() and part == part.lower() for part in entry.split(" ")), f"{name}: {entry!r}"


def test_a_listed_word_with_a_nukta_is_found_however_it_is_typed():
    # The lists keep the natural spelling (dhadkan with the dot under the letter). The cleaning
    # removes the dot on both sides, so the dot never matters when typing.
    listed = "\u0927\u0921" + NUKTA + "\u0915\u0928"  # written as parts: letter + separate nukta
    one_piece = "\u0927" + chr(0x095C) + "\u0915\u0928"  # the one-code-point form of the same letter
    without_dot = "\u0927\u0921\u0915\u0928"
    for typed in (listed, one_piece, without_dot):
        assert LX.help.matches(tokens_of(typed)), ascii(typed)
    assert LX.future.matches(tokens_of("\u0925\u094b\u0921" + NUKTA + "\u0940 \u0926\u0947\u0930"))


# Only two lists are built from building blocks in BOTH scripts on purpose (reviewer: a recogniser may
# mix scripts, "tablet ली", "गोली li", "5 गोली"). Every other entry stays in one script.
MIXED_SCRIPT_BUILDS = {
    "taken": set(lexicon._product(lexicon.MEDICINE_WORDS, lexicon.TAKEN_ENDINGS)),
    "extra_dose": set(lexicon._product(lexicon.NUMBER_WORDS, lexicon.MEDICINE_WORDS)),
}


def scripts_of(entry):
    return {"latin" if ch.isascii() else "devanagari" for ch in entry if ch != " "}


@pytest.mark.parametrize("name", NAMES)
def test_an_entry_does_not_mix_scripts(name):
    allowed = MIXED_SCRIPT_BUILDS.get(name, set())
    for entry in lexicon.CATEGORIES[name]:
        if len(scripts_of(entry)) > 1:
            assert entry in allowed, f"{name}: {ascii(entry)} mixes scripts and is not a building-block product"


@pytest.mark.parametrize("name", sorted(MIXED_SCRIPT_BUILDS))
def test_the_mixed_script_products_really_exist(name):
    # keeps the exception honest: the two lists must really contain such products
    mixed = [e for e in lexicon.CATEGORIES[name] if len(scripts_of(e)) > 1]
    assert len(mixed) > 100
    assert set(mixed) <= MIXED_SCRIPT_BUILDS[name]


@pytest.mark.parametrize("name", NAMES)
def test_every_cleaned_word_is_one_script_and_only_letters(name):
    for phrase in getattr(LX, name):
        for word in phrase:
            ascii_word = word.isascii()
            if ascii_word:
                assert all(ch.isalnum() and ch == ch.lower() for ch in word), (name, phrase)
            else:
                assert all("ऀ" <= ch <= "ॿ" for ch in word), (name, ascii(phrase))
                assert CANDRABINDU not in word  # it always becomes the anusvara
                # the nukta is ignored only after ja, pha, kha, dda, ddha; it never survives there
                for before, after in zip(word, word[1:]):
                    assert not (after == NUKTA and before in "जफखडढ"), (name, ascii(phrase))
                assert not any(ch in "०१२३४५६७८९" for ch in word)  # Devanagari digits became ASCII


# ---------------------------------------------------------------------------
# Duplicates and redundancy
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
def test_no_two_entries_look_the_same_after_cleaning(name):
    entries = lexicon.CATEGORIES[name]
    cleaned = [phrase_tokens(entry) for entry in entries]
    counts = collections.Counter(cleaned)
    duplicates = sorted({" ".join(c) for c, n in counts.items() if n > 1})
    assert not duplicates, f"{name}: duplicates after cleaning: {duplicates}"
    assert len(getattr(LX, name)) == len(entries)


# A longer entry that contains a shorter entry of the same list is redundant for matching. The reviewer
# approved exactly these, and they are kept as written so that the sheet and the file say the same
# thing. "ke liye" also tells Stage 2 that "liye" belongs to the marker. Nothing else may be redundant.
APPROVED_REDUNDANT_ENTRIES = {
    "question": {("कौन", "कौन सा"), ("कौन", "कौन सी")},
    "help": {("chot", "chot lagi"), ("michla", "je michla"), ("चोट", "चोट लगी"), ("मिचला", "जी मिचला")},
    "repeat": {("louder", "speak louder"), ("slowly", "speak slowly")},
    "future": {("roz", "har roz"), ("रोज", "हर रोज")},
    "qualifiers": {("ke", "ke liye"), ("के", "के लिए")},
}


def covered_pairs(name):
    phrase_set = getattr(LX, name)
    return {(small, big) for big in phrase_set for small in phrase_set.found_in(big) if small != big}


@pytest.mark.parametrize("name", NAMES)
def test_no_entry_is_hidden_inside_a_longer_entry_of_the_same_list(name):
    allowed = {(phrase_tokens(a), phrase_tokens(b)) for a, b in APPROVED_REDUNDANT_ENTRIES.get(name, set())}
    assert covered_pairs(name) == allowed


@pytest.mark.parametrize(
    "name, minimum",
    [
        ("conjunctions", 15), ("negations", 15), ("question", 5), ("help", 60), ("taken", 40),
        ("take_verbs", 10), ("forgot", 10), ("no_fillers", 10), ("repeat", 40), ("affirmative", 20),
        ("other_time", 15), ("future", 15), ("extra_dose", 10), ("qualifiers", 6), ("other_activity", 20),
        ("unsure", 15), ("missed", 15), ("descriptors", 25), ("medicine_words", 25),
    ],
)
def test_a_list_has_not_been_accidentally_emptied(name, minimum):
    # A guard against losing half a list in an edit; adding words never breaks it.
    assert len(getattr(LX, name)) >= minimum


def test_each_main_list_has_both_hindi_scripts_and_english():
    for name in ("help", "taken", "repeat", "negations", "affirmative"):
        entries = lexicon.CATEGORIES[name]
        assert any(not entry.isascii() for entry in entries), f"{name}: no Devanagari entries"
        assert any(entry.isascii() for entry in entries), f"{name}: no Latin-letter entries"


def test_phrases_are_short():
    for name in NAMES:
        for phrase in getattr(LX, name):
            assert 1 <= len(phrase) <= 5, (name, ascii(phrase))


# ---------------------------------------------------------------------------
# The lists must not contradict each other
# ---------------------------------------------------------------------------
INTENTIONAL_OVERLAPS = {
    # words that may stand next to "nahi" ("ji nahi") and are also a bare "yes" on their own
    frozenset({"no_fillers", "affirmative"}): {
        ("bilkul",), ("je",), ("ji",), ("जी",), ("बिल्कुल",), ("बिलकुल",),  # the last two added by the reviewer
    },
}


def test_lists_share_no_exact_phrase_except_the_listed_ones():
    for a, b in itertools.combinations(NAMES, 2):
        shared = getattr(LX, a).phrases & getattr(LX, b).phrases
        allowed = INTENTIONAL_OVERLAPS.get(frozenset({a, b}), set())
        assert shared == allowed, f"{a} and {b} share {sorted(shared)}"


def test_the_listed_overlap_really_exists():
    # keeps the whitelist honest: if the overlap disappears, delete it from INTENTIONAL_OVERLAPS
    for pair, words in INTENTIONAL_OVERLAPS.items():
        a, b = sorted(pair)
        assert words <= (getattr(LX, a).phrases & getattr(LX, b).phrases)


def test_joining_words_are_single_words_and_appear_only_in_the_whole_reply_lists():
    assert all(len(phrase) == 1 for phrase in LX.conjunctions)
    joining = LX.conjunctions.words
    for name in NAMES:
        if name == "conjunctions" or name in lexicon.WHOLE_REPLY_LISTS:
            continue
        for phrase in getattr(LX, name):
            assert not set(phrase) & joining, f"{name}: {phrase} uses a joining word, so it could never match"


def test_the_whole_reply_lists_are_exactly_the_four_the_reviewer_needs():
    assert lexicon.WHOLE_REPLY_LISTS == {"help", "question", "unsure", "extra_dose"}
    assert lexicon.WHOLE_REPLY_LISTS <= set(NAMES) - {"conjunctions"}


def test_the_whole_reply_lists_that_use_a_joining_word_really_do():
    # keeps the exception honest: question has "ya nahi", extra_dose has "ek aur"
    joining = LX.conjunctions.words
    with_joining = {
        name for name in lexicon.WHOLE_REPLY_LISTS if any(set(phrase) & joining for phrase in getattr(LX, name))
    }
    assert with_joining == {"question", "extra_dose"}


def test_negations_are_single_words():
    assert all(len(phrase) == 1 for phrase in LX.negations)


def test_a_taken_phrase_never_contains_a_negation():
    negations = LX.negations.words
    for phrase in LX.taken:
        assert not set(phrase) & negations, phrase


def test_a_take_verb_or_forgot_phrase_never_contains_a_negation():
    negations = LX.negations.words
    for name in ("take_verbs", "forgot"):
        for phrase in getattr(LX, name):
            assert not set(phrase) & negations, (name, phrase)


def test_help_phrases_with_a_negation_are_exactly_these():
    # "theek nahi", "not well" ... mean "unwell" only together. Any other help phrase with a
    # negation would be a surprise.
    expected = {
        phrase_tokens(text)
        for text in (
            "theek nahi", "thik nahi", "ठीक नहीं", "not well", "not feeling well", "dont feel well",
            "not feel well",
            # added by the reviewer: breath, and not wanting to live (both are alerts)
            "saas nahi aa", "सास नहीं आ", "jeena nahi", "जीना नहीं",
        )
    }
    negations = LX.negations.words
    actual = {phrase for phrase in LX.help if set(phrase) & negations}
    assert actual == expected


BLOCKER_LISTS = ("help", "forgot", "repeat", "question", "unsure", "missed", "extra_dose", "descriptors", "negations")


def test_a_taken_phrase_never_contains_a_blocking_or_alert_phrase():
    for name in BLOCKER_LISTS:
        blockers = getattr(LX, name)
        for taken in LX.taken:
            assert not blockers.found_in(taken), f"taken {taken} contains {name} {blockers.found_in(taken)}"


def test_a_blocking_or_alert_phrase_never_contains_a_taken_phrase():
    for name in BLOCKER_LISTS:
        for phrase in getattr(LX, name):
            assert not LX.taken.found_in(phrase), f"{name} {phrase} contains taken {LX.taken.found_in(phrase)}"


def test_a_repeat_phrase_with_a_negation_is_a_sentence_about_not_understanding_or_hearing():
    negations = LX.negations.words
    understanding = {"samajh", "samaj", "samjh", "samjha", "sunai", "sunayi", "awaz", "समझ", "समझा", "सुनाई", "आवाज"}
    with_negation = [phrase for phrase in LX.repeat if set(phrase) & negations]
    assert with_negation, "the approved example 'mujhe samajh nahi aaya' needs such phrases"
    for phrase in with_negation:
        assert phrase[0] in understanding, phrase


# ---------------------------------------------------------------------------
# What the plan promised is present (in Latin letters and in Devanagari)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name, text",
    [
        ("taken", "le li"), ("taken", "Le li"), ("taken", "ले ली"), ("taken", "maine li"), ("taken", "dawai li"),
        ("negations", "nahi"), ("negations", "नहीं"), ("negations", "nahin"), ("negations", "nhi"), ("negations", "no"),
        ("no_fillers", "abhi"), ("no_fillers", "अभी"),
        ("repeat", "dobara batao"), ("repeat", "दोबारा बताओ"), ("repeat", "phir se bolo"),
        ("repeat", "samajh nahi aaya"), ("repeat", "समझ नहीं आया"), ("repeat", "samajh nahi aayi"),
        ("help", "bachao"), ("help", "बचाओ"), ("help", "madad"), ("help", "chakkar"), ("help", "emergency"), ("help", "112"),
        ("question", "kya"), ("question", "क्या"),
        ("affirmative", "haan"), ("affirmative", "हाँ"), ("affirmative", "ji"), ("affirmative", "ok"),
        ("forgot", "bhool gaya"), ("forgot", "भूल गया"),
        ("qualifiers", "wali"), ("qualifiers", "वाली"),
    ],
)
def test_the_words_of_the_plan_are_present(name, text):
    assert phrase_tokens(text) in getattr(LX, name), (name, text)


def test_both_spellings_of_yes_are_the_same_listed_word():
    assert phrase_tokens("हाँ") == phrase_tokens("हां")
    assert phrase_tokens("हाँ") in LX.affirmative


def test_the_spelling_variants_of_aaya_are_found_by_the_same_phrase():
    for typed in ("samajh nahi aaya", "samajh nahi aya", "samajh nahi aayaa"):
        assert LX.repeat.matches(tokens_of(typed)), typed


# ---------------------------------------------------------------------------
# Sentences that must NEVER be read as "taken"
# ---------------------------------------------------------------------------
NEVER_TAKEN = [
    "li", "liya", "lia", "ली", "लिया",  # a lone verb (could be anything)
    "maine khana kha liya", "khana kha liya", "kha li", "kha liya", "chai pi li", "paani pi liya",  # food
    "kuch kha liya", "biscuit kha liya",
    "haan", "ji", "ok", "theek hai", "bilkul", "हाँ", "जी", "ठीक है",  # only a "yes"
    "khali", "pili goli", "dawai khatam ho gayi", "ho gaya", "it took a while", "took", "took a long time",
    "nahi li", "abhi nahi", "maine nahi li", "dawai nahi li", "नहीं ली", "mat li",
    "dobara batao", "mujhe samajh nahi aaya", "bachao",
    "bhool gaya", "kal li thi",  # "kal li thi" is a different day, not "le li"
    "lunga", "baad mein lunga", "lene wala hoon", "abhi lunga",
    "kya maine li", "maine li kya",  # "maine li" is found here; the question rule (Stage 2) must win
]
# The last two are listed to document a fact, not a wish: see the test below.
FOUND_BUT_HANDLED_LATER = {"maine li kya", "kya maine li"}


@pytest.mark.parametrize("typed", [t for t in NEVER_TAKEN if t not in FOUND_BUT_HANDLED_LATER])
def test_these_replies_do_not_match_any_taken_phrase(typed):
    assert LX.taken.found_in(tokens_of(typed)) == (), typed


def test_a_question_that_contains_a_taken_phrase_is_flagged_as_a_question_too():
    # Stage 1 only finds words. These replies DO contain "maine li", so the Stage 2 rule order
    # must check for a question first (rule R2). This test pins that fact down.
    for typed in FOUND_BUT_HANDLED_LATER:
        tokens = tokens_of(typed)
        assert LX.taken.matches(tokens), typed
        assert LX.question.matches(tokens), typed


def test_the_negated_take_contains_a_taken_phrase_so_stage_2_must_check_the_negation_first():
    # "nahi, le li" and "le li nahi" in ONE clause: both a negation and a taken phrase are present.
    for typed in ("nahi le li", "le li nahi", "maine dawai nahi le li"):
        tokens = tokens_of(typed)
        assert LX.taken.matches(tokens) and LX.negations.matches(tokens), typed


def test_a_medicine_noun_is_never_enough_alone():
    for noun in ("dawai", "goli", "tablet", "दवा", "गोली"):
        assert LX.taken.found_in(tokens_of(noun)) == (), noun
        assert LX.taken.found_in(tokens_of(noun + " ready")) == (), noun


def test_these_clear_statements_are_found():
    for typed in (
        "le li", "Maine le li", "maine dawai le li", "dawai li", "dawai kha li", "goli pi li", "dawa liya",
        "maine liya", "le liya", "maine goli li", "tablet li", "I took it", "I have taken it",
        "I already took my medicine", "ले ली", "मैंने दवा ले ली", "दवा खा ली", "दवा खा लिया", "गोली ली",
    ):
        assert LX.taken.matches(tokens_of(typed)), typed


# ---------------------------------------------------------------------------
# Help, repeat, question, other lists: spot checks of real replies
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "typed",
    [
        "bachao", "Bachao bachao!", "mujhe chakkar aa raha hai", "seene mein dard hai", "madad karo",
        "doctor bulao", "gir gaya", "I feel dizzy", "I am in pain", "call 112", "call an ambulance",
        "not feeling well", "I don't feel well", "mujhe theek nahi lag raha", "tabiyat kharab hai",
        "मुझे चक्कर आ रहा है", "बचाओ", "मदद करो", "मेरी तबीयत ठीक नहीं है", "सांस नहीं ले पा रहा", "dard nahi hai",
        "madad nahi chahiye", "le li but chakkar aa raha hai", "i fell down", "feeling weak",
        "heart attack", "I can't breathe",
    ],
)
def test_help_words_are_found(typed):
    assert LX.help.matches(tokens_of(typed)), typed


@pytest.mark.parametrize(
    "typed",
    [
        "le li", "maine dawai le li", "nahi li", "abhi nahi", "dobara batao", "mujhe samajh nahi aaya",
        "haan", "ok", "theek hai", "thik hai", "all fine", "I feel fine", "next week", "this weak tea",
        "doctor ne kaha tha", "kya maine li", "kal doctor ke paas jaana hai", "feel", "fell", "weak", "week",
        # the same kind of ordinary reply in Devanagari
        "ले ली", "मैंने दवा ले ली", "नहीं ली", "अभी नहीं", "हाँ", "ठीक है", "दोबारा बताओ", "मुझे समझ नहीं आया",
        "कल डॉक्टर के पास जाना है", "क्या मैंने ली",
    ],
)
def test_ordinary_replies_do_not_trigger_help(typed):
    # "fell" and "weak" are in this list because the cleaning squeezes double letters: "fell" and
    # "feel" become the same word, and "weak" and "week" too. They are not help words on their own.
    assert not LX.help.matches(tokens_of(typed)), typed


@pytest.mark.parametrize(
    "typed",
    [
        "dobara batao", "Dobara bolo", "phir se batao", "ek baar sunao", "dobara bata do", "mujhe samajh nahi aaya",
        "samajh nahi aya", "samajh mein nahi aaya", "sunai nahi diya", "please repeat", "say again", "once more",
        "दोबारा बताओ", "मुझे समझ नहीं आया", "फिर से बोलो", "सुनाई नहीं दिया",
    ],
)
def test_repeat_requests_are_found(typed):
    assert LX.repeat.matches(tokens_of(typed)), typed


@pytest.mark.parametrize("typed", ["batao", "kya kaha", "haan", "le li", "dobara le li", "samajh gaya", "samajh gayi", "nahi"])
def test_these_are_not_repeat_requests(typed):
    # "kya kaha" is deliberately not listed (it contains the question word "kya"); a bare "batao" is
    # an order, not a request to repeat. "samajh gaya" means "I understood".
    assert not LX.repeat.matches(tokens_of(typed)), typed


def test_an_extra_dose_word_is_found_in_dobara_le_li():
    tokens = tokens_of("dobara le li")
    assert LX.extra_dose.matches(tokens)
    assert LX.taken.matches(tokens)  # so Stage 2 must check extra-dose words before it accepts "taken"
    assert not LX.repeat.matches(tokens)


@pytest.mark.parametrize(
    "typed, name",
    [
        ("kya maine li", "question"), ("did I take it", "question"), ("Have I taken it", "question"),
        ("क्या मैंने ली", "question"), ("subah le li", "other_time"), ("kal le li", "other_time"),
        ("कल ले ली", "other_time"), ("baad mein lunga", "future"), ("lunga", "future"), ("will take it", "future"),
        ("BP wali goli", "qualifiers"), ("बीपी वाली गोली", "qualifiers"), ("sugar wala", "qualifiers"),
        ("khana kha ke le li", "other_activity"), ("chai ke saath le li", "other_activity"), ("चाय पी ली", "other_activity"),
        ("haan ji", "affirmative"), ("yes", "affirmative"), ("जी हाँ", "affirmative"),
        ("bhool gaya", "forgot"), ("I forgot", "forgot"), ("भूल गई", "forgot"),
    ],
)
def test_other_lists_find_their_words(typed, name):
    assert getattr(LX, name).matches(tokens_of(typed)), (typed, name)


def test_pehle_is_not_an_other_time_word():
    # "pehle hi le li" ("I already took it") is a common true answer. See OTHER_TIME_WORDS.
    assert not LX.other_time.matches(tokens_of("pehle hi le li"))
    assert not LX.other_time.matches(tokens_of("already took it"))


# ---------------------------------------------------------------------------
# The compiled lists
# ---------------------------------------------------------------------------
def test_get_lexicon_is_computed_once():
    # (not compared with the LX captured at import time: other tests clear the cache on purpose,
    # and the result must not depend on the order in which tests run)
    assert get_lexicon() is get_lexicon()


def test_a_compiled_lexicon_cannot_be_changed():
    import dataclasses

    with pytest.raises(dataclasses.FrozenInstanceError):
        LX.help = PhraseSet([("x",)])  # type: ignore[misc]
    with pytest.raises(AttributeError):
        LX.help.phrases.add(("x",))  # a frozenset


def test_rebuilding_the_lexicon_gives_the_same_lists():
    first = {name: getattr(LX, name).phrases for name in NAMES}
    intent.get_lexicon.cache_clear()
    try:
        rebuilt = get_lexicon()
        assert {name: getattr(rebuilt, name).phrases for name in NAMES} == first
    finally:
        intent.get_lexicon.cache_clear()
        get_lexicon()


def test_the_lists_are_only_read_not_modified_by_matching():
    before = {name: getattr(LX, name).phrases for name in NAMES}
    for typed in ("le li", "nahi", "bachao " * 50, "dobara batao"):
        for name in NAMES:
            getattr(LX, name).found_in(tokens_of(typed))
    assert {name: getattr(LX, name).phrases for name in NAMES} == before


def test_every_listed_phrase_can_be_found_in_a_reply_that_contains_it():
    # one pass over every phrase of every list: found_in must report it
    for name in NAMES:
        phrase_set = getattr(LX, name)
        for phrase in phrase_set:
            assert phrase in phrase_set.found_in(("pad",) + phrase + ("pad",)), (name, ascii(phrase))
            if len(phrase) > 1:  # a word in between breaks the phrase
                broken = phrase[:1] + ("pad",) + phrase[1:]
                assert phrase not in phrase_set.found_in(broken), (name, ascii(phrase))
