"""Milestone 4, Stage 1c: tests for the four corrections of 23 Nov 2026 (revision 1c).

These tests need no database and no web server. They only prove what Stage 1 does: CLEAN a typed
reply, SPLIT it into words and FIND listed phrases. None of them says what a reply MEANS; the final
rules (Stage 2) are not written yet. "Found" always means "the word is in the list", never "taken".

The four corrections:
  1. "chh" is kept. "chot" (an injury, a help word) and "chhoot" (to slip away, a missed dose) are
     different words, while ordinary stretched spellings such as "nahiii" are still cleaned.
  2. Three false-"taken" gaps are closed: "tab" / "तब" (other time), the money words (other
     activity) and a digit stuck to a letter ("2goli" is read as "2 goli").
  3. The Devanagari ending "खा चुके" is NOT added: it waits for a Hindi reviewer.
  4. Everything the project lead asked to keep is still as it was (no-fillers, extra-dose, food and
     drink, unsure, nukta and matra handling, Marathi kept out, no fuzzy matching).

Devanagari is written out as real text (UTF-8). The nukta is written with chr() because it is easy
to lose in an editor.
"""

import importlib.util
import itertools
import pathlib
import unicodedata

import pytest

from app.services import intent, lexicon
from app.services.intent import get_lexicon, phrase_tokens, prepare

LX = get_lexicon()
NUKTA = chr(0x093C)


def found(name, text):
    """The phrases of list `name` that Stage 1 finds in the typed reply `text`."""
    return get_lexicon().find(name, prepare(text))


def has(name, text):
    return bool(found(name, text))


def as_text(phrases):
    return [" ".join(phrase) for phrase in phrases]


def clause_view(text):
    """For each clause of the reply: {list name: [phrases found in that one clause]}.

    This is the view Stage 2 will use for "is a medicine word in the same clause as the money
    word?". (find() only reports a reply as a whole.)
    """
    out = []
    for clause in prepare(text).clauses:
        out.append(
            {
                name: as_text(getattr(LX, name).found_in(clause))
                for name in lexicon.CATEGORIES
                if name != "conjunctions" and name not in lexicon.WHOLE_REPLY_LISTS
            }
        )
    return out


# ===========================================================================
# Correction 1: "chh" is kept
# ===========================================================================
@pytest.mark.parametrize("typed", ["chhoot", "chhooot", "chhhoot", "chhhhhoot", "CHHOOT", "Chhoot", "cchhoot"])
def test_chhoot_in_any_stretch_cleans_to_chhot(typed):
    assert phrase_tokens(typed) == ("chhot",)


@pytest.mark.parametrize("typed", ["chot", "choot", "chooot", "CHOT", "Chot", "ccchot"])
def test_chot_in_any_stretch_cleans_to_chot(typed):
    assert phrase_tokens(typed) == ("chot",)


def test_chot_and_chhoot_stay_two_different_words():
    assert phrase_tokens("chot") != phrase_tokens("chhoot")
    assert phrase_tokens("chot") == ("chot",)
    assert phrase_tokens("chhoot") == ("chhot",)


@pytest.mark.parametrize("a,b", [("choti", "chhoti"), ("chooti", "chhooti"), ("chutti", "chhutti"), ("chut", "chhut")])
def test_a_single_ch_and_a_double_chh_are_never_the_same_word(a, b):
    assert phrase_tokens(a) != phrase_tokens(b)


def test_a_long_run_of_h_after_c_keeps_exactly_two_h():
    assert phrase_tokens("chhhhh") == ("chh",)
    assert phrase_tokens("chhhhhhhhhhhhhhhhhhhhhhhhhhhh") == ("chh",)


def test_the_word_chot_is_still_a_help_word_and_was_not_deleted_to_hide_the_clash():
    assert "chot" in lexicon.HELP_PHRASES
    assert "chot lagi" in lexicon.HELP_PHRASES
    assert ("chot",) in LX.help
    assert ("chot", "lagi") in LX.help


@pytest.mark.parametrize(
    "typed",
    ["chot lagi", "mujhe chot lagi hai", "chot lagi thi", "CHOT LAGI", "chooot lagi", "mujhe chot lagi hai, madad karo", "मुझे chot lagi"],
)
def test_chot_lagi_still_matches_help(typed):
    assert ("chot", "lagi") in found("help", typed)
    assert ("chot",) in found("help", typed)


@pytest.mark.parametrize(
    "typed",
    [
        "chhoot gayi",
        "chhoot gaya",
        "chhut gayi",
        "chhut gaya",
        "chhooot gayi",
        "chhhoot gayi",
        "CHHOOT GAYI",
        "Chhoot Gayi!",
        "goli chhoot gayi",
        "aaj ki goli chhoot gayi",
        "chhoot gayi.",
        "chhoot gayi thi",
    ],
)
def test_chhoot_gayi_matches_missed_and_never_help(typed):
    assert found("missed", typed)
    assert found("help", typed) == ()


def test_chhoot_gayi_is_not_read_as_taken_or_as_a_question():
    for typed in ("chhoot gayi", "chhoot gaya", "chhut gayi"):
        assert found("taken", typed) == ()
        assert found("question", typed) == ()


def test_a_reply_with_both_a_missed_dose_and_an_injury_finds_both_lists():
    typed = "goli chhoot gayi, mujhe chot lagi"
    assert found("missed", typed)
    assert ("chot",) in found("help", typed)


def test_the_missed_entries_for_chhoot_are_the_spelled_out_chh_forms():
    assert ("chhot", "gayi") in LX.missed
    assert ("chhot", "gaya") in LX.missed
    assert ("chhut", "gayi") in LX.missed
    assert ("chhut", "gaya") in LX.missed


def test_chhoti_and_choti_are_two_explicit_descriptor_entries():
    assert ("chhoti",) in LX.descriptors
    assert ("choti",) in LX.descriptors
    assert "chhoti" in lexicon.DESCRIPTOR_WORDS
    assert "choti" in lexicon.DESCRIPTOR_WORDS


@pytest.mark.parametrize(
    "typed,expected",
    [("chhoti goli", "chhoti"), ("choti goli", "choti"), ("chhooti goli", "chhoti"), ("chooti goli", "choti"), ("छोटी गोली", "छोटी")],
)
def test_chhoti_and_choti_are_found_as_descriptors_by_their_own_entries(typed, expected):
    assert (expected,) in found("descriptors", typed)
    assert ("goli",) in found("medicine_words", typed) or ("गोली",) in found("medicine_words", typed)


def test_neither_chhoti_nor_choti_is_a_help_or_a_missed_word():
    for typed in ("chhoti", "choti", "chhoti goli", "choti goli"):
        assert found("help", typed) == ()
        assert found("missed", typed) == ()
        assert found("taken", typed) == ()


def test_chhutti_and_chutti_are_explicit_other_activity_entries_and_are_different_words():
    assert phrase_tokens("chhutti") != phrase_tokens("chutti")
    assert ("chhuti",) in LX.other_activity
    assert ("chuti",) in LX.other_activity
    assert has("other_activity", "chhutti le li")
    assert has("other_activity", "chutti le li")


def test_choot_gaya_is_a_known_limitation_it_reads_as_chot_and_raises_help_and_not_missed():
    # "choot" (one c-h) is read as "chot", the injury word. This is the over-alert direction: the
    # caregiver may get a help alert for a plain "missed" reply. Typing it as "chhoot" or "chhut"
    # gives "missed". Stage 1c does not list "chut gaya" / "choot gaya" as missed spellings.
    assert phrase_tokens("choot gaya") == ("chot", "gaya")
    assert ("chot",) in found("help", "choot gaya")
    assert found("missed", "choot gaya") == ()
    assert found("missed", "chut gaya") == ()


@pytest.mark.parametrize(
    "typed,name,phrase",
    [
        ("che goli", "extra_dose", ("che", "goli")),
        ("chah goli", "extra_dose", ("chah", "goli")),
        ("andhera cha", "help", ("andhera", "cha")),
        ("achha", "affirmative", ("achha",)),
        ("acha", "affirmative", ("acha",)),
        ("accha", "affirmative", ("acha",)),
    ],
)
def test_the_spellings_that_used_to_squeeze_into_a_listed_word_are_still_found(typed, name, phrase):
    assert phrase in found(name, typed)


@pytest.mark.parametrize(
    "typed,expected",
    [
        ("nahiii", "nahi"),
        ("nahiiii", "nahi"),
        ("nahhhi", "nahi"),
        ("nahhhiii", "nahi"),
        ("baaaas", "bas"),
        ("khhana", "khana"),
        ("ghhar", "ghar"),
        ("thhik", "thik"),
        ("bhhai", "bhai"),
        ("shhh", "sh"),
        ("ahhh", "ah"),
    ],
)
def test_ordinary_stretched_spellings_are_still_cleaned(typed, expected):
    assert phrase_tokens(typed) == (expected,)


def test_a_stretched_nahi_is_still_a_negation():
    assert ("nahi",) in found("negations", "nahiii")
    assert ("nahi",) in found("negations", "nahhhi li")


def test_only_h_directly_after_c_is_exempt():
    # kh, gh, th, bh, sh and a lone h are still squeezed to one h
    for typed, expected in (("khh", "kh"), ("ghh", "gh"), ("thh", "th"), ("bhh", "bh"), ("shh", "sh"), ("hh", "h")):
        assert phrase_tokens(typed) == (expected,)


def test_c_alone_and_other_repeated_letters_are_still_squeezed():
    assert phrase_tokens("ccc") == ("c",)
    assert phrase_tokens("cchoot") == ("chot",)
    assert phrase_tokens("aaa") == ("a",)
    assert phrase_tokens("oo") == ("o",)


# ===========================================================================
# Correction 2a: "tab" and "तब" are other-time words
# ===========================================================================
def test_tab_and_tab_in_devanagari_are_other_time_entries():
    assert "tab" in lexicon.OTHER_TIME_WORDS
    assert "तब" in lexicon.OTHER_TIME_WORDS
    assert ("tab",) in LX.other_time
    assert ("तब",) in LX.other_time


@pytest.mark.parametrize(
    "typed,word",
    [
        ("tab maine li", "tab"),
        ("तब मैंने ली", "तब"),
        ("tab मैंने ली", "tab"),  # Latin and Devanagari in one reply
        ("तब maine li", "तब"),
        ("goli tab le li", "tab"),
        ("TAB maine li", "tab"),
        ("Tab, maine li", "tab"),
        ("तब, मैंने ली", "तब"),
        ("tab tak nahi li", "tab"),
        ("tab", "tab"),
        ("तब", "तब"),
    ],
)
def test_tab_is_found_as_other_time(typed, word):
    assert (word,) in found("other_time", typed)


@pytest.mark.parametrize(
    "typed",
    ["tablet le li", "tablets le li", "tabiyat theek nahi", "tabyat kharab", "table pe rakhi hai", "तबीयत ठीक नहीं", "तबियत खराब", "तबला"],
)
def test_words_that_only_begin_with_tab_are_not_other_time(typed):
    assert found("other_time", typed) == ()


def test_tab_is_in_no_list_except_other_time():
    for name in lexicon.CATEGORIES:
        if name == "other_time":
            continue
        assert ("tab",) not in getattr(LX, name), name
        assert ("तब",) not in getattr(LX, name), name


def test_the_other_time_word_sits_in_the_same_clause_as_the_taken_statement():
    clauses = clause_view("tab maine li")
    assert len(clauses) == 1
    assert clauses[0]["other_time"] == ["tab"]
    assert "maine li" in clauses[0]["taken"]


def test_a_tab_in_a_separate_statement_is_a_separate_clause():
    clauses = clause_view("tab nahi, maine li")
    assert any("tab" in c["other_time"] for c in clauses)
    assert any("maine li" in c["taken"] for c in clauses)
    assert not any("tab" in c["other_time"] and "maine li" in c["taken"] for c in clauses)


def test_known_cost_goli_tab_le_li_is_flagged_as_other_time_so_the_elder_is_asked_again():
    # "BP ki goli tab le li" ("I took the BP pill then") is found as other time. Stage 2 will ask
    # again. That is the safe direction: no "taken" is recorded without a clear statement.
    assert ("tab",) in found("other_time", "BP ki goli tab le li")
    assert ("le", "li") in found("taken", "BP ki goli tab le li")


def test_the_older_other_time_words_are_all_still_there():
    for word in ("kal", "parso", "subah", "dopahar", "shaam", "raat", "yesterday", "tomorrow", "कल", "परसों", "सुबह", "दोपहर", "शाम", "रात", "pichle", "pichli", "पिछले", "पिछली"):
        assert phrase_tokens(word) in LX.other_time, word


# ===========================================================================
# Correction 2b: money words are other-activity words
# ===========================================================================
MONEY_WORDS = ("paise", "paisa", "rupaye", "rupaya", "पैसे", "पैसा", "रुपये", "रुपया")


def test_the_eight_money_words_are_in_the_lexicon_file_literally():
    for word in MONEY_WORDS:
        assert word in lexicon.OTHER_ACTIVITY_WORDS


@pytest.mark.parametrize("word", MONEY_WORDS)
def test_each_money_word_is_an_other_activity_entry(word):
    assert phrase_tokens(word) in LX.other_activity
    assert phrase_tokens(word) == (word,)  # cleaning leaves each of them as written


@pytest.mark.parametrize("word", MONEY_WORDS)
@pytest.mark.parametrize("template", ["{} le li", "maine {} le li", "{} ले ली", "मैंने {} ले ली", "{}", "{} liya"])
def test_a_money_word_is_found_wherever_it_stands_in_the_reply(word, template):
    assert (word,) in found("other_activity", template.format(word))


@pytest.mark.parametrize(
    "typed,word",
    [
        ("मैंने paise le li", "paise"),
        ("maine पैसे le li", "पैसे"),
        ("paisa ले ली", "paisa"),
        ("rupaya ले ली", "rupaya"),
        ("रुपये le li", "रुपये"),
        ("maine रुपया ले लिया", "रुपया"),
    ],
)
def test_money_words_are_found_in_mixed_latin_and_devanagari_replies(typed, word):
    assert (word,) in found("other_activity", typed)
    assert found("medicine_words", typed) == ()


@pytest.mark.parametrize("typed", ["maine paise le li", "paisa le li", "मैंने पैसे ले ली", "रुपये le li", "rupaya ले ली", "500 rupaye le li", "500rupaye le li"])
def test_a_bare_le_li_about_money_has_no_medicine_word_in_its_clause(typed):
    clauses = clause_view(typed)
    assert any(c["other_activity"] for c in clauses)
    assert all(c["medicine_words"] == [] for c in clauses)
    assert any(c["taken"] for c in clauses)  # the words "le li" are still found; Stage 2 will block them


@pytest.mark.parametrize("typed", ["paise ki goli le li", "rupaye wali goli le li", "पैसे की गोली ले ली", "goli ke paise le li"])
def test_a_money_word_next_to_a_medicine_word_is_visible_in_the_same_clause(typed):
    clauses = clause_view(typed)
    assert any(c["other_activity"] and c["medicine_words"] for c in clauses)


@pytest.mark.parametrize("typed", ["pass le li", "paas le li", "pais le li", "पास ले ली", "रूप ले ली"])
def test_look_alike_words_are_not_money_words(typed):
    assert found("other_activity", typed) == ()


def test_money_words_are_in_no_list_except_other_activity():
    for name in lexicon.CATEGORIES:
        if name == "other_activity":
            continue
        for word in MONEY_WORDS:
            assert (word,) not in getattr(LX, name), (name, word)


def test_a_money_word_never_appears_in_a_taken_phrase():
    for phrase in LX.taken:
        assert not set(phrase) & {w for w in MONEY_WORDS}, phrase


def test_the_earlier_other_activity_words_are_all_still_there():
    for word in ("khana", "roti", "chai", "paani", "doodh", "lunch", "dinner", "tea", "water", "kharid", "bought", "खाना", "रोटी", "चाय", "पानी", "दूध", "chhutti", "chutti", "salah", "सलाह"):
        assert phrase_tokens(word) in LX.other_activity, word
    assert len(LX.other_activity) == 89


# ===========================================================================
# Correction 2c: a digit stuck to a letter is split ("2goli" -> "2 goli")
# ===========================================================================
@pytest.mark.parametrize(
    "typed,expected",
    [
        ("2goli", ("2", "goli")),
        ("5गोली", ("5", "गोली")),
        ("२goli", ("2", "goli")),  # Devanagari digit two
        ("２goli", ("2", "goli")),  # full-width digit two
        ("goli2", ("goli", "2")),
        ("goli२", ("goli", "2")),
        ("2goli3", ("2", "goli", "3")),
        ("a1b2", ("a", "1", "b", "2")),
        ("500rupaye", ("500", "rupaye")),
        ("2ली", ("2", "ली")),
        ("108mg", ("108", "mg")),
        ("5mg", ("5", "mg")),
    ],
)
def test_a_digit_and_a_letter_with_no_space_are_two_words(typed, expected):
    assert phrase_tokens(typed) == expected


@pytest.mark.parametrize("typed,expected", [("108", ("108",)), ("2", ("2",)), ("goli", ("goli",)), ("२५", ("25",)), ("गोली", ("गोली",)), ("1 2", ("1", "2"))])
def test_a_pure_number_or_a_pure_word_is_never_cut(typed, expected):
    assert phrase_tokens(typed) == expected


def test_no_word_ever_mixes_a_digit_and_a_letter():
    pieces = ["2", "g", "ग", "५", "ो", " ", "a", chr(0x0301), "-"]
    for size in range(1, 5):
        for combo in itertools.product(pieces, repeat=size):
            for token in phrase_tokens("".join(combo)):
                digits = any(unicodedata.category(ch) == "Nd" for ch in token)
                letters = any(unicodedata.category(ch).startswith("L") for ch in token)
                assert not (digits and letters), (combo, token)


@pytest.mark.parametrize("stuck,spaced", [("2goli le li", "2 goli le li"), ("5गोली ले ली", "5 गोली ले ली"), ("२goli le li", "2 goli le li"), ("2goli", "2 goli"), ("3goliyan", "3 goliyan")])
def test_a_stuck_digit_gives_the_same_result_as_a_spaced_one_in_every_list(stuck, spaced):
    for name in lexicon.CATEGORIES:
        if name == "conjunctions":
            continue
        assert found(name, stuck) == found(name, spaced), name


@pytest.mark.parametrize("typed,phrase", [("2goli le li", ("2", "goli")), ("5गोली ले ली", ("5", "गोली")), ("२goli le li", ("2", "goli")), ("2 goli le li", ("2", "goli")), ("do goli le li", ("do", "goli"))])
def test_two_or_more_pills_are_found_as_an_extra_dose_phrase_however_they_are_typed(typed, phrase):
    assert phrase in found("extra_dose", typed)
    assert ("le", "li") in found("taken", typed) or ("ले", "ली") in found("taken", typed)


@pytest.mark.parametrize("typed", ["1goli le li", "1 goli le li", "ek goli le li", "5mg le li", "5 mg le li", "500mg le li", "१गोली ले ली"])
def test_one_pill_and_a_strength_are_not_an_extra_dose(typed):
    assert found("extra_dose", typed) == ()


def test_goli_followed_by_a_stuck_number_is_split_but_no_listed_phrase_has_the_number_last():
    # "goli2" becomes "goli 2". The lists only have the number BEFORE the word ("2 goli"), so this
    # is not found as an extra dose. This was already true of "goli 2" typed with a space.
    assert phrase_tokens("goli2") == ("goli", "2")
    assert found("extra_dose", "goli2 le li") == found("extra_dose", "goli 2 le li") == ()


def test_known_cost_a_dose_strength_of_108_is_now_the_help_number_108():
    # "108mg" used to be one unknown word "108mg". It is now "108 mg" and "108" is the ambulance
    # number in the help list. Over-alert direction: the caregiver is told, never the other way.
    assert ("108",) in found("help", "108mg")
    assert ("108",) in found("help", "108 mg")
    assert found("help", "500mg") == ()
    assert found("help", "5mg") == ()


def test_the_help_numbers_are_still_found_when_a_letter_is_stuck_to_them():
    assert ("112",) in found("help", "112aao")
    assert ("108",) in found("help", "ambulance108")


# ===========================================================================
# Correction 3: the Devanagari "khaa chuke" ending waits for a Hindi reviewer
# ===========================================================================
APPROVED_DEVANAGARI_ENDINGS = ("ली", "लिया", "खा ली", "खा लिया", "पी ली", "पी लिया", "खा चुका", "खा चुकी", "खाई", "खायी", "खाया")
APPROVED_LATIN_ENDINGS = ("li", "liya", "lia", "kha li", "kha liya", "pi li", "pi liya", "kha chuka", "kha chuki", "kha chuke", "khayi", "khaya")
PENDING_ENDING = "खा चुके"


def test_the_approved_taken_endings_are_exactly_these_and_the_pending_one_is_not_among_them():
    assert tuple(lexicon.TAKEN_ENDINGS) == APPROVED_LATIN_ENDINGS + APPROVED_DEVANAGARI_ENDINGS
    assert PENDING_ENDING not in lexicon.TAKEN_ENDINGS


def test_the_pending_ending_is_in_no_list_of_the_lexicon_file():
    for name, entries in lexicon.CATEGORIES.items():
        for entry in entries:
            assert PENDING_ENDING not in entry, (name, entry)


@pytest.mark.parametrize("typed", ["गोली खा चुके", "दवाई खा चुके", "खा चुके", "टेबलेट खा चुके", "मैंने गोली खा चुके"])
def test_the_devanagari_khaa_chuke_is_not_found_as_taken_until_it_is_reviewed(typed):
    assert found("taken", typed) == ()


def test_the_devanagari_khaa_chuke_stays_unrecognised_so_the_elder_is_asked_again():
    # Not found as taken, not found as anything that could record a dose.
    for name in ("taken", "missed", "forgot", "affirmative", "help", "extra_dose", "unsure"):
        assert found(name, "गोली खा चुके") == (), name


def test_no_taken_phrase_ends_in_devanagari_khaa_chuke():
    chuke = phrase_tokens(PENDING_ENDING)
    for phrase in LX.taken:
        assert phrase[-2:] != chuke, phrase


@pytest.mark.parametrize("typed", ["goli kha chuke", "dawai kha chuke", "गोली kha chuke", "goli khaa chuke", "le chuke", "ले चुके", "गोली खा चुका", "गोली खा चुकी"])
def test_the_other_chuka_forms_that_were_approved_are_unchanged(typed):
    assert found("taken", typed)


def test_the_lexicon_file_says_the_ending_is_pending():
    assert "NOT in TAKEN_ENDINGS" in lexicon.__doc__
    assert PENDING_ENDING in lexicon.__doc__


# ===========================================================================
# Correction 4: the decisions that had to be kept
# ===========================================================================
def test_the_extra_no_fillers_are_still_not_applied():
    for word in ("main", "mai", "ab", "aaj", "beta", "beti", "मैं", "अब", "आज", "बेटा", "बेटी"):
        assert phrase_tokens(word) not in LX.no_fillers, word
    assert len(LX.no_fillers) == 19
    approved = ("ji", "jee", "abhi", "tak", "bilkul", "to", "toh", "yet", "please", "जी", "अभी", "तक", "बिल्कुल", "बिलकुल", "तो", "maine", "mene", "मैंने", "मैने")
    assert tuple(lexicon.NO_FILLERS) == approved
    assert {phrase_tokens(word) for word in approved} == set(LX.no_fillers)  # "jee" is cleaned to "je"


def test_the_list_sizes_the_project_lead_asked_to_keep_are_unchanged():
    assert len(LX.extra_dose) == 1411
    assert len(LX.unsure) == 18
    assert len(LX.other_activity) == 89
    assert len(LX.no_fillers) == 19


def test_the_unsure_list_is_as_approved():
    assert {phrase_tokens(word) for word in lexicon.UNSURE_WORDS} == set(LX.unsure)
    assert len(lexicon.UNSURE_WORDS) == 18
    for word in ("shayad", "lagta", "yaad", "pata", "maybe", "perhaps", "probably", "शायद", "लगता", "याद", "पता"):
        assert phrase_tokens(word) in LX.unsure, word


def test_the_food_and_drink_words_are_still_other_activity():
    for typed in ("khana khaya", "chai pi li", "paani pi liya", "doodh le li", "roti kha li", "खाना खाया", "चाय पी ली", "lunch le li"):
        assert has("other_activity", typed), typed


def test_the_extra_dose_words_are_still_found():
    for typed in ("dobara le li", "do goli le li", "double dose", "twice", "zyada le li", "दोबारा ले ली", "एक्स्ट्रा", "aadhi goli", "half tablet"):
        assert has("extra_dose", typed), typed


def test_the_nukta_is_still_dropped_only_after_the_five_listed_letters():
    for letter in ("ज", "फ", "ख", "ड", "ढ"):
        assert phrase_tokens(letter + NUKTA + "ा") == phrase_tokens(letter + "ा")
    assert phrase_tokens("ज़रूर") == phrase_tokens("जरूर")
    assert phrase_tokens("फ़ल") == phrase_tokens("फल")
    # after any other letter the nukta is kept, so it is a different word
    assert phrase_tokens("क" + NUKTA + "ल") != phrase_tokens("कल")
    assert phrase_tokens("क" + NUKTA + "ल") == ("क" + NUKTA + "ल",)


def test_the_vowel_signs_are_still_all_different_sounds():
    words = [phrase_tokens(f"ल{sign}") for sign in ("ि", "ी", "ु", "ू", "े", "ै", "ो", "ौ")]
    assert len(set(words)) == len(words)
    assert phrase_tokens("लि") != phrase_tokens("ली")
    assert phrase_tokens("पिछली") != phrase_tokens("पीछली")
    assert not has("taken", "गोली लि")
    assert has("taken", "गोली ली")


def test_a_few_spelling_variants_are_still_joined_and_nothing_else_is():
    for variant in ("nahin", "nahee", "nhi", "nhin", "nehi"):
        assert phrase_tokens(variant) == ("nahi",), variant
    for variant in ("नही", "नहिं", "नहि"):
        assert phrase_tokens(variant) == ("नहीं",), variant
    # an unlisted near-spelling is NOT joined (no guessing)
    assert phrase_tokens("nahu") == ("nahu",)
    assert phrase_tokens("naha") == ("naha",)


MARATHI_WORDS = ("घेतली", "घेतले", "गोळी", "औषध", "नाही", "नको", "झाली", "आहे", "मी", "तुम्ही", "पोटात", "दुखत")


def test_marathi_is_still_kept_out():
    assert importlib.util.find_spec("app.services.lexicon_mr") is None
    assert not hasattr(lexicon, "MARATHI_PHRASES")
    listed = {word for name in lexicon.CATEGORIES for phrase in getattr(LX, name) for word in phrase}
    for word in MARATHI_WORDS:
        assert phrase_tokens(word)[0] not in listed, word


def test_a_marathi_reply_finds_nothing_in_the_taken_lists():
    for typed in ("मी गोळी घेतली", "औषध घेतले", "मी औषध घेतलं नाही"):
        assert found("taken", typed) == ()


@pytest.mark.parametrize("typed", ["maien li", "mane li", "maine il", "goli ly", "goli lu", "maine ly", "goli leila"])
def test_near_miss_spellings_find_no_taken_phrase(typed):
    # transposed, dropped or swapped letters are never guessed into a listed phrase
    assert found("taken", typed) == ()


@pytest.mark.parametrize("typed,expected", [("goli khaa chuke", ("goli", "kha", "chuke")), ("maine liyaa", ("maine", "liya"))])
def test_a_repeated_letter_is_cleaned_which_is_not_guessing(typed, expected):
    # "khaa" -> "kha" and "liyaa" -> "liya" are the repeated-letter rule, the same for every word
    assert phrase_tokens(typed) == expected
    assert found("taken", typed)


def test_intent_py_uses_no_fuzzy_matching_library():
    source = pathlib.Path(intent.__file__).read_text(encoding="ascii")
    for banned in ("difflib", "rapidfuzz", "fuzzywuzzy", "Levenshtein", "levenshtein", "jellyfish", "edit_distance", "get_close_matches", "SequenceMatcher", "thefuzz"):
        assert banned not in source, banned
