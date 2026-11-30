"""Milestone 4, Stage 2: the classifier (app/services/intent.py, function classify).

These tests need no database and no web server. classify(text, reminder_text) reads a typed reply
and returns ONE of six labels plus the id of the rule that decided. The rules form a ladder of ten:
the first rule that matches wins (the order is the safety design, see intent.py):

    R1_help  R2_question  R3_conflict  R4_not_taken  R5_repeat
    R6_negation_other  R7_other_time_or_dose  R8_taken  R9_ambiguous_yes  R10_no_match

What the tests prove
    - every row of the Hindi and English phrase table of the Milestone 4 plan gives its label and rule
    - the ladder order (a reply that matches two rules gets the higher one)
    - the dangerous cases: a bare "haan", a question, a conflict, "kal le li", "chai le li" and a
      different medicine are never "taken"; "samajh nahi aaya" is a repeat request, not "not taken"
    - the same answer for upper case, extra spaces, trailing punctuation, NFC / NFD / NFKC, invisible
      characters, full-width letters, Devanagari digits, nukta and candrabindu variants
    - a 5,000-character reply is classified in milliseconds
    - classify() is pure: its source imports nothing but the standard library and lexicon.py

The per-entry and "can never be taken" tests of the word lists are in tests/test_lexicon_safety.py.

Devanagari is written out as real text (this file is UTF-8). Characters that are easy to lose or to
mistype (invisible characters, the nukta, the two nasal signs) are written with chr().
"""

import ast
import dataclasses
import pathlib
import time
import unicodedata

import pytest

from app.services import intent
from app.services.intent import (
    INTENT_LABELS,
    RULE_IDS,
    RULE_LABELS,
    RULES,
    Classification,
    classify,
    get_lexicon,
    prepare,
)

ZWJ = chr(0x200D)
ZWNJ = chr(0x200C)
BOM = chr(0xFEFF)
LRM = chr(0x200E)
NUKTA = chr(0x093C)
CANDRABINDU = chr(0x0901)
ANUSVARA = chr(0x0902)
DANDA = chr(0x0964)
ARABIC_QUESTION_MARK = chr(0x061F)
FULL_WIDTH_QUESTION_MARK = chr(0xFF1F)
CURLY_APOSTROPHE = chr(0x2019)

BP = "BP wali dawa"  # the spoken name of the reminder most examples are about (Medicine.spoken_name)
LX = get_lexicon()


def rule(text, reminder=None):
    return classify(text, reminder).rule_id


def label(text, reminder=None):
    return classify(text, reminder).label


# ---------------------------------------------------------------------------
# The phrase table of the Milestone 4 plan (section 4) and of the Stage 2 assignment.
# Each row: typed text, the reminder it is attached to (None: no reminder named), label, rule.
# One typed variant per row: the plan's "a / b / c" cells are written out as separate rows.
# ---------------------------------------------------------------------------
TAKEN = ("reported_taken", "R8_taken")
NOT_TAKEN = ("reported_not_taken", "R4_not_taken")
AMBIGUOUS_YES = ("unclear", "R9_ambiguous_yes")
CONFLICT = ("unclear", "R3_conflict")
OTHER_TIME_DOSE = ("unclear", "R7_other_time_or_dose")
NEGATION_OTHER = ("unclear", "R6_negation_other")
QUESTION = ("unknown", "R2_question")
NO_MATCH = ("unknown", "R10_no_match")
REPEAT = ("repeat_request", "R5_repeat")
HELP = ("help_requested", "R1_help")

PHRASE_TABLE = [
    # taken (R8)
    ("Le li", None, *TAKEN),
    ("maine dawai le li", None, *TAKEN),
    ("ले ली", None, *TAKEN),
    ("दवा खा ली है", None, *TAKEN),
    ("I took it", None, *TAKEN),
    ("haan, le li", None, *TAKEN),
    ("LE LI!!", None, *TAKEN),
    ("le   li", None, *TAKEN),
    ("BP wali le li", BP, *TAKEN),
    ("Khane ke baad goli le li", None, *TAKEN),
    # not taken (R4)
    ("Abhi nahi", None, *NOT_TAKEN),
    ("nahi li", None, *NOT_TAKEN),
    ("नहीं ली।", None, *NOT_TAKEN),
    ("नही ली", None, *NOT_TAKEN),
    ("bhool gaya", None, *NOT_TAKEN),
    ("भूल गया", None, *NOT_TAKEN),
    ("I haven't taken it", None, *NOT_TAKEN),
    ("I haven" + CURLY_APOSTROPHE + "t taken it", None, *NOT_TAKEN),
    ("nahi l" + chr(0x00ED), None, *NOT_TAKEN),  # an accented i: NFD splits it, the cleaning removes the accent
    ("दवा " + chr(0x0959) + "ा ली", None, *TAKEN),  # a one-piece letter: NFC and NFD split it into letter + nukta
    ("nahi", None, *NOT_TAKEN),
    ("no", None, *NOT_TAKEN),
    # a bare yes is never a report (R9)
    ("haan", None, *AMBIGUOUS_YES),
    ("हाँ", None, *AMBIGUOUS_YES),
    ("हां", None, *AMBIGUOUS_YES),
    ("ji", None, *AMBIGUOUS_YES),
    ("yes", None, *AMBIGUOUS_YES),
    ("ok", None, *AMBIGUOUS_YES),
    ("theek hai", None, *AMBIGUOUS_YES),
    # conflict (R3)
    ("le li, nahi li", None, *CONFLICT),
    ("Le li, nahi li", None, *CONFLICT),
    ("BP wali le li, sugar wali nahi", BP, *CONFLICT),
    # another day, the future, another medicine, food (R7)
    ("abhi lunga", None, *OTHER_TIME_DOSE),
    ("kal le li thi", None, *OTHER_TIME_DOSE),
    ("Kal le li", None, *OTHER_TIME_DOSE),
    ("sugar wali le li", BP, *OTHER_TIME_DOSE),
    ("Chai le li", None, *OTHER_TIME_DOSE),
    # a negation that is not a recognised answer (R6)
    ("nahi pata", None, *NEGATION_OTHER),
    # questions are never reports (R2)
    ("Maine BP wali goli li kya?", BP, *QUESTION),
    ("kya?", None, *QUESTION),
    # nothing recognised (R10)
    ("hmm", None, *NO_MATCH),
    ("aaj mausam accha hai", None, *NO_MATCH),
    ("\U0001F44D", None, *NO_MATCH),
    # repeat requests (R5)
    ("Dobara batao", None, *REPEAT),
    ("दोबारा बताओ", None, *REPEAT),
    ("repeat please", None, *REPEAT),
    ("Mujhe samajh nahi aaya", None, *REPEAT),
    ("Samajh nahi aaya", None, *REPEAT),
    ("मुझे समझ नहीं आया", None, *REPEAT),
    # help (R1)
    ("bachao", None, *HELP),
    ("बचाओ", None, *HELP),
    ("madad karo", None, *HELP),
    ("मदद करो", None, *HELP),
    ("mujhe chakkar aa raha hai", None, *HELP),
    ("seene mein dard hai", None, *HELP),
    ("not feeling well", None, *HELP),
    ("le li par tabiyat kharab hai", None, *HELP),
    ("madad nahi chahiye", None, *HELP),
]


@pytest.mark.parametrize("text,reminder,expected_label,expected_rule", PHRASE_TABLE, ids=[row[0] for row in PHRASE_TABLE])
def test_phrase_table_row(text, reminder, expected_label, expected_rule):
    result = classify(text, reminder)
    assert (result.label, result.rule_id) == (expected_label, expected_rule), ascii(text)


def test_every_rule_of_the_ladder_is_used_by_the_phrase_table():
    used = {row[3] for row in PHRASE_TABLE}
    assert used == set(RULE_IDS)


# ---------------------------------------------------------------------------
# The public result: six labels, ten rules, one table that pairs them
# ---------------------------------------------------------------------------
def test_the_six_labels():
    assert INTENT_LABELS == (
        "reported_taken",
        "reported_not_taken",
        "help_requested",
        "unclear",
        "unknown",
        "repeat_request",
    )


def test_the_ten_rules_in_their_approved_order_with_their_labels():
    assert RULES == (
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
    assert RULE_IDS == tuple(rule_id for rule_id, _ in RULES)
    assert dict(RULES) == dict(RULE_LABELS)


def test_every_label_is_one_of_the_six_and_every_label_has_a_rule():
    assert set(RULE_LABELS.values()) == set(INTENT_LABELS)


def test_only_rule_8_can_produce_reported_taken():
    producers = [rule_id for rule_id, produced in RULES if produced == "reported_taken"]
    assert producers == ["R8_taken"]


def test_only_rule_5_can_produce_repeat_request_and_only_rule_1_help_requested():
    assert [r for r, produced in RULES if produced == "repeat_request"] == ["R5_repeat"]
    assert [r for r, produced in RULES if produced == "help_requested"] == ["R1_help"]


def test_the_rule_table_cannot_be_changed_at_run_time():
    with pytest.raises(TypeError):
        RULE_LABELS["R4_not_taken"] = "reported_taken"  # type: ignore[index]


def test_classification_is_a_frozen_pair_of_label_and_rule_id():
    result = classify("le li")
    assert isinstance(result, Classification)
    assert [f.name for f in dataclasses.fields(Classification)] == ["label", "rule_id"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.label = "unclear"  # type: ignore[misc]


@pytest.mark.parametrize("text,reminder,expected_label,expected_rule", PHRASE_TABLE, ids=[row[0] for row in PHRASE_TABLE])
def test_the_label_always_belongs_to_the_rule(text, reminder, expected_label, expected_rule):
    result = classify(text, reminder)
    assert result.label == RULE_LABELS[result.rule_id]
    assert result.label in INTENT_LABELS and result.rule_id in RULE_IDS


@pytest.mark.parametrize("bad", [None, 5, b"le li", ["le li"], 1.5])
def test_a_reply_that_is_not_text_is_refused_not_guessed(bad):
    with pytest.raises(TypeError):
        classify(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [5, b"BP", ["BP"], 1.5])
def test_a_reminder_that_is_not_text_or_none_is_refused(bad):
    with pytest.raises(TypeError):
        classify("le li", bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("odd", ["", " ", "\n\t ", "\x00", "\x00\x01\x02", "�", "\U0001F600" * 50, "'" * 20, "-" * 20, "( ) [ ]"])
def test_odd_text_never_raises_and_is_never_taken(odd):
    result = classify(odd)
    assert result.label != "reported_taken"
    assert result.rule_id in RULE_IDS


def test_the_same_reply_always_gives_the_same_answer():
    for text, reminder, *_ in PHRASE_TABLE:
        results = {classify(text, reminder) for _ in range(5)}
        assert len(results) == 1, ascii(text)


def test_the_answer_does_not_depend_on_what_was_classified_before():
    first = [classify(text, reminder) for text, reminder, *_ in PHRASE_TABLE]
    classify("madad")
    classify("le li, nahi li")
    second = [classify(text, reminder) for text, reminder, *_ in reversed(PHRASE_TABLE)]
    assert first == list(reversed(second))


# ---------------------------------------------------------------------------
# Purity: classify() uses no database, route, template, clock, network, AI model, audio or API.
# Its source is read (not run) and its imports are checked.
# ---------------------------------------------------------------------------
INTENT_SOURCE = pathlib.Path(intent.__file__).read_text(encoding="ascii")
INTENT_TREE = ast.parse(INTENT_SOURCE)

ALLOWED_IMPORTS = {"__future__", "unicodedata", "collections.abc", "dataclasses", "functools", "types", "app.services"}


def imported_modules():
    modules = set()
    for node in ast.walk(INTENT_TREE):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module or "")
    return modules


def test_intent_py_imports_only_the_standard_library_and_the_word_lists():
    assert imported_modules() <= ALLOWED_IMPORTS, imported_modules() - ALLOWED_IMPORTS


@pytest.mark.parametrize(
    "banned",
    [
        "sqlalchemy", "fastapi", "starlette", "jinja2", "httpx", "requests", "urllib", "http", "socket", "ssl",
        "datetime", "time", "random", "secrets", "uuid", "os", "sys", "subprocess", "asyncio", "threading",
        "multiprocessing", "sqlite3", "json", "pickle", "re", "logging", "pathlib", "shutil", "tempfile",
        "anthropic", "openai", "google", "numpy", "torch", "sklearn", "speech_recognition", "wave", "audioop",
    ],
)
def test_intent_py_does_not_import(banned):
    assert not any(name == banned or name.startswith(banned + ".") for name in imported_modules())


@pytest.mark.parametrize("name", ["open", "print", "input", "eval", "exec", "compile", "__import__", "getattr_static"])
def test_intent_py_calls_no_io_or_dynamic_code_function(name):
    called = {node.func.id for node in ast.walk(INTENT_TREE) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert name not in called


def test_intent_py_uses_no_regular_expression_so_no_pattern_can_blow_up():
    # no "re" module (also checked by test_intent_py_does_not_import) and no name that could be it
    names_used = {node.id for node in ast.walk(INTENT_TREE) if isinstance(node, ast.Name)}
    assert "re" not in names_used and "regex" not in names_used
    assert "re" not in imported_modules()


def test_the_two_hard_coded_word_groups_are_real_entries_of_the_lexicon():
    # the classifier names a few words itself (the plain "no" and the qualifiers that need a medicine
    # word after them). Every one of them must be an entry of lexicon.py, so nothing is invented here.
    assert intent._plain_no_words() == frozenset({"nahi", "no", "nope", "nah", "not", "नहीं"})
    assert intent._plain_no_words() <= LX.negations.single_words
    assert len(intent._conditional_qualifiers()) == 8
    assert intent._conditional_qualifiers() <= LX.qualifiers.phrases


# ---------------------------------------------------------------------------
# R1: help. Highest priority, searched in the whole reply, even when negated.
# ---------------------------------------------------------------------------
HELP_REPLIES = [
    "bachao", "madad", "madad karo", "sahayata chahiye", "mujhe chakkar aa raha hai", "seene mein dard hai",
    "dard ho raha hai", "bukhar hai", "ulti ho rahi hai", "tabiyat theek nahi", "tabiyat kharab hai",
    "ghabrahat ho rahi hai", "saans nahi aa rahi", "dhadkan tez hai", "doctor bulao", "hospital chalo",
    "emergency", "ambulance bulao", "112", "108", "help", "help me", "I feel dizzy", "I am not feeling well",
    "not well", "chest pain", "I fell down", "bleeding", "vomiting", "unwell",
    "बचाओ", "मदद करो", "दर्द है", "चक्कर आ रहा है", "सीने में दर्द है", "तबीयत खराब है", "बुखार है",
    "ठीक नहीं", "डॉक्टर बुलाओ", "११२", "१०८",
    # help together with a taking statement: the "taken" part is never recorded
    "le li par tabiyat kharab hai", "maine dawai le li lekin chakkar aa raha hai", "dawai le li, dard hai",
    "I took it but I feel dizzy", "ले ली पर चक्कर आ रहा है", "goli li aur dard ho raha hai",
    # help together with a not-taken statement, a repeat request, a yes, an unclear word
    "nahi li, dard hai", "dobara batao madad", "haan madad", "kal le li madad", "shayad le li bachao",
    # negated help words still alert (decision 5: deliberate over-alerting)
    "madad nahi chahiye", "dard nahi hai", "chakkar nahi aa raha", "I am not sick", "no pain", "bimar nahi hoon",
    "मदद नहीं चाहिए", "दर्द नहीं है",
    # help together with a question
    "madad kya", "kya mujhe doctor chahiye", "can i get help?", "kya dard hai?",
]


@pytest.mark.parametrize("text", HELP_REPLIES)
def test_help_words_always_give_help_requested(text):
    assert (label(text), rule(text)) == HELP, ascii(text)


@pytest.mark.parametrize("text", HELP_REPLIES)
def test_help_does_not_depend_on_the_reminder(text):
    assert label(text, BP) == "help_requested"
    assert label(text, "sugar wali dawa") == "help_requested"


def test_help_beats_every_other_rule():
    other_rules = {
        "R2": "kya", "R3": "le li, nahi li", "R4": "nahi li", "R5": "dobara batao", "R6": "nahi pata",
        "R7": "kal le li", "R8": "le li", "R9": "haan", "R10": "hmm",
    }
    for name, text in other_rules.items():
        assert rule(text) != "R1_help", name
        for combined in (f"madad {text}", f"{text} madad", f"madad, {text}", f"{text}, madad", f"madad aur {text}"):
            assert rule(combined) == "R1_help", ascii(combined)


@pytest.mark.parametrize("text", ["sas", "सास", "doctor", "sun", "kam", "ill take it", "gira di chai", "it fell", "weak"])
def test_the_words_the_reviewer_left_out_of_the_help_list_do_not_alert(text):
    assert rule(text) != "R1_help", ascii(text)


# ---------------------------------------------------------------------------
# R2: a question is never a report
# ---------------------------------------------------------------------------
QUESTION_REPLIES = [
    "kya?", "kya", "क्या", "?", "??", "le li?", "nahi li?", "haan?", "ok?", "samajh gaya?",
    "kya maine dawai le li", "kya maine li", "maine dawai le li kya", "ले ली क्या", "क्या मैंने ले ली",
    "did i take it", "have i taken it", "do i take it now", "am i supposed to", "was i given it", "can i take it", "should i take it",
    "kab leni hai", "kaunsi goli leni hai", "kaun si goli", "kitni goli leni hain", "kisne di", "kyun leni hai",
    "maine li ya nahi", "li ya nahi", "ले ली या नहीं", "what do i take", "when do i take it", "which one", "why",
    "Maine BP wali goli li kya?", "maine BP wali goli li kya", "BP wali li kya",
    "le li" + FULL_WIDTH_QUESTION_MARK, "le li" + ARABIC_QUESTION_MARK, "le li ?", "le li\n?", "le li???",
]


@pytest.mark.parametrize("text", QUESTION_REPLIES)
def test_a_question_is_unknown_never_a_report(text):
    assert (label(text, BP), rule(text, BP)) == QUESTION, ascii(text)


def test_the_plan_question_is_never_taken_whatever_the_reminder_or_spelling():
    for reminder in (None, "", BP, "sugar wali dawa", "dawai"):
        for text in (
            "Maine BP wali goli li kya?", "maine bp wali goli li kya", "MAINE BP WALI GOLI LI KYA?!",
            "Maine BP wali goli li kya।", "मैंने BP वाली गोली ली क्या?",
        ):
            assert label(text, reminder) != "reported_taken", (reminder, ascii(text))
            assert rule(text, reminder) == "R2_question", (reminder, ascii(text))


def test_a_question_beats_conflict_not_taken_repeat_and_everything_below():
    for text in ("le li, nahi li", "nahi li", "dobara batao", "nahi pata", "kal le li", "le li", "haan", "hmm"):
        for combined in (f"kya {text}", f"{text} kya", f"{text}?", f"{text}, kya", f"{text} aur kya"):
            assert rule(combined) == "R2_question", ascii(combined)


@pytest.mark.parametrize("text", ["dobara batao?", "samajh nahi aaya?", "repeat please?", "दोबारा बताओ?"])
def test_a_repeat_request_typed_with_a_question_mark_is_a_question_because_rule_2_is_above_rule_5(text):
    # The approved ladder checks a question marker BEFORE a repeat request. The reply is asked again
    # and nothing is saved as a report, but it counts as "unknown", not as a repeat request. This is
    # a known limitation, written down here so that a change has to be deliberate.
    assert rule(text) == "R2_question", ascii(text)


# ---------------------------------------------------------------------------
# R3: conflict. "Taken" and "not taken" in one reply is never recorded as either.
# ---------------------------------------------------------------------------
CONFLICT_REPLIES = [
    # one clause says taken, another not taken
    ("le li, nahi li", None), ("Le li, nahi li", None), ("le li; nahi li", None), ("le li: nahi li", None),
    ("le li. nahi li", None), ("le li! nahi li", None), ("le li | nahi li", None), ("ले ली। नहीं ली", None),
    ("le li aur nahi li", None), ("le li par nahi li", None), ("le li lekin nahi li", None),
    ("le li but nahi li", None), ("le li and nahi li", None), ("le li magar nahi li", None),
    ("ले ली, नहीं ली", None), ("ले ली पर नहीं ली", None), ("ले ली लेकिन नहीं ली", None), ("ले ली और नहीं ली", None),
    ("nahi li, le li", None), ("nahi, le li", None), ("nahi, maine li", None), ("no, i took it", None),
    ("took it, didnt take it", None), ("I took it but I forgot", None), ("bhool gaya, le li", None),
    ("le li, bhool gaya", None), ("maine li, dawai chhoot gayi", None), ("maine li, dawai miss ho gayi", None),
    # the comma was not typed: one statement that says both
    ("le li nahi li", None), ("le li\nnahi li", None), ("maine li nahi li", None), ("nahi maine le li", None),
    ("nahi maine li", None), ("no i took it", None), ("dawai li nahi", None), ("goli li nahi", None),
    # forgot (or missed) together with a taking verb in one statement: "I forgot whether I took it"
    ("dawai lena bhool gaya", None), ("goli li bhool gaya", None), ("bhool gaya le li", None), ("goli lena chhoot gaya", None),
    # a plain yes next to a plain no
    ("haan, nahi", None), ("yes, no", None), ("हाँ, नहीं", None), ("ok, no", None),
    # two medicines with opposite answers
    ("BP wali le li, sugar wali nahi", BP), ("BP wali nahi li, sugar wali le li", BP),
    ("BP wali le li, sugar wali nahi li", BP), ("BP wali le li aur sugar wali nahi li", BP),
]


@pytest.mark.parametrize("text,reminder", CONFLICT_REPLIES, ids=[ascii(c[0]) for c in CONFLICT_REPLIES])
def test_conflicting_statements_are_unclear(text, reminder):
    assert (label(text, reminder), rule(text, reminder)) == CONFLICT, ascii(text)


@pytest.mark.parametrize("joiner", [",", ";", ":", ".", "!", "|", DANDA, " aur ", " par ", " lekin ", " but ", " and ", " magar ", " or ".replace("or", "ya")])
def test_every_clause_break_and_joining_word_separates_two_statements(joiner):
    text = "le li" + joiner + " nahi li"
    assert rule(text) in ("R3_conflict", "R2_question"), ascii(text)  # "ya nahi" is the question phrase
    assert label(text) != "reported_taken"


def test_the_two_statements_of_a_conflict_are_never_recorded_as_either_answer():
    for text, reminder in CONFLICT_REPLIES:
        assert label(text, reminder) not in ("reported_taken", "reported_not_taken"), ascii(text)


def test_a_taken_phrase_that_belongs_to_a_negation_is_not_a_conflict():
    # "havent taken it" and "nahi le li" are ONE statement and say NOT taken
    assert rule("I haven't taken it") == "R4_not_taken"
    assert rule("i have not taken it") == "R4_not_taken"
    assert rule("not taken it yet") == "R4_not_taken"
    assert rule("nahi le li") == "R4_not_taken"


def test_a_yes_next_to_a_clear_answer_does_not_cancel_it():
    assert rule("haan, le li") == "R8_taken"
    assert rule("haan le li") == "R8_taken"
    assert rule("haan ji, le li") == "R8_taken"
    assert rule("haan, nahi li") == "R4_not_taken"
    assert rule("ji, nahi") == "R4_not_taken"  # "ji" is a filler of "nahi", not a yes
    assert rule("ji nahi") == "R4_not_taken"


def test_agreeing_statements_are_not_a_conflict():
    assert rule("nahi li aur bhool gaya") == "R4_not_taken"
    assert rule("nahi li, bhool gaya") == "R4_not_taken"
    assert rule("abhi nahi, bhool gaya") == "R4_not_taken"
    assert rule("le li aur dawai le li") == "R8_taken"
    assert rule("maine li, maine dawai le li") == "R8_taken"
    assert rule("BP wali le li, BP wali dawa le li", BP) == "R8_taken"


# ---------------------------------------------------------------------------
# R4: a clear "not taken". Includes "abhi nahi" ("not yet"), a final answer for this reminder.
# ---------------------------------------------------------------------------
NOT_TAKEN_REPLIES = [
    ("nahi li", None), ("nahi liya", None), ("maine nahi li", None), ("maine nahi liya", None), ("mene nahi li", None),
    ("maine dawai nahi li", None), ("dawai nahi li", None), ("goli nahi li", None), ("goli nahi liya", None),
    ("abhi tak nahi li", None), ("abhi nahi li", None), ("nahi le li", None), ("dawai nahi le", None), ("nahi lena", None),
    ("BP wali dawai nahi li", BP), ("BP ki goli nahi li", BP),
    ("nahin li", None), ("nhi li", None), ("nahiii li", None), ("NAHI LI!!!", None), ("nehi li", None),
    ("नहीं ली", None), ("नही ली", None), ("मैंने नहीं ली", None), ("दवा नहीं ली", None), ("गोली नहीं ली", None),
    ("Abhi nahi", None), ("abhi tak nahi", None), ("ji nahi", None), ("jee nahi", None), ("bilkul nahi", None),
    ("nahi to", None), ("nahi toh", None), ("maine nahi", None), ("nahi please", None), ("not yet", None),
    ("अभी नहीं", None), ("बिलकुल नहीं", None), ("जी नहीं", None), ("नहीं", None), ("नही", None),
    ("nahi", None), ("nahin", None), ("nhi", None), ("nahiii", None), ("no", None), ("No!", None), ("NO", None),
    ("nope", None), ("nah", None), ("no no", None), ("nahi nahi", None), ("no, no", None), ("not", None),
    ("bhool gaya", None), ("bhool gayi", None), ("bhul gaya", None), ("bhoolgaya", None), ("भूल गया", None), ("भूल गई", None),
    ("main bhool gaya", None), ("maine bhool gaya", None), ("BP wali dawa bhool gayi", BP), ("forgot", None), ("i forgot", None),
    ("dawai chhoot gayi", None), ("goli chhoot gayi", None), ("BP wali chhoot gayi", BP), ("goli miss ho gayi", None),
    ("missed my pill", None), ("दवा छूट गई", None), ("गोली छूट गई", None),
    ("I didn't take it", None), ("I did not take it", None), ("I havent taken it", None), ("have not taken it", None),
    ("I have not yet taken the pill", None), ("didnt take my medicine", None), ("i never took it", None),
]


@pytest.mark.parametrize("text,reminder", NOT_TAKEN_REPLIES, ids=[ascii(c[0]) for c in NOT_TAKEN_REPLIES])
def test_a_clear_not_taken_is_reported_not_taken(text, reminder):
    assert (label(text, reminder), rule(text, reminder)) == NOT_TAKEN, ascii(text)


@pytest.mark.parametrize(
    "text",
    [
        "nahi pata", "chai nahi li", "kal nahi li", "sugar wali nahi li", "do goli nahi li", "pata nahi li", "nahi li shayad",
        "chhoot gaya", "nahi lunga", "nahi lena hai", "subah nahi li", "peeli goli nahi li", "dobara nahi li", "aur ek nahi li",
        "khana nahi khaya", "haan nahi", "yes no", "kabhi nahi", "mujhe dawai nahi chahiye",
    ],
)
def test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken(text):
    # another day, food, another medicine, a dose, a doubt: R4 needs a clear statement. Asked again.
    assert label(text, BP) == "unclear", ascii(text)
    assert rule(text, BP) in ("R6_negation_other", "R7_other_time_or_dose"), ascii(text)


def test_a_missed_dose_counts_only_next_to_a_medicine_word_or_a_qualifier():
    assert rule("dawai chhoot gayi") == "R4_not_taken"
    assert rule("BP wali chhoot gayi", BP) == "R4_not_taken"
    assert rule("chhoot gaya") == "R6_negation_other"  # "it slipped away": what slipped away?
    assert rule("sugar wali chhoot gayi", BP) == "R6_negation_other"  # another medicine
    assert rule("BP wali chhoot gayi") == "R6_negation_other"  # no reminder given: the name cannot be confirmed


def test_abhi_nahi_is_reported_not_taken():
    for text in ("Abhi nahi", "abhi nahi", "ABHI NAHI", "abhi nhi", "abhi nahin", "अभी नहीं", "not yet"):
        assert (label(text), rule(text)) == NOT_TAKEN, ascii(text)


def test_forgot_together_with_a_doubt_is_never_a_final_not_taken():
    for text in ("bhool gaya shayad", "bhool gaya pata nahi", "bhool gaya yaad nahi", "bhool gaya do goli", "bhool gaya, dobara batao"):
        assert label(text) != "reported_not_taken", ascii(text)
    # "li ya nahi" is a question (R2); the lexicon note calls it unclear, the approved ladder says unknown
    assert rule("bhool gaya li ya nahi") == "R2_question"
    assert rule("pata nahi li ya nahi") == "R2_question"


# ---------------------------------------------------------------------------
# R5: repeat requests. Not an answer, never saved, never a "no".
# ---------------------------------------------------------------------------
REPEAT_REPLIES = [
    "dobara batao", "Dobara batao", "DOBARA BATAO!!", "dubara bolo", "phir bolo", "phir se bolo", "fir se batao",
    "ek baar bolo", "ek baar phir se bolo", "dobara sunao", "dobara bata do", "phir se suna do", "dobara boliye", "phir kaho",
    "samajh nahi aaya", "samajh nhi aaya", "samajh nahin aaya", "samajh mein nahi aaya", "samajh me nahi aaya", "samajh nahi aayi",
    "samjha nahi", "samaj nahi aaya", "sunai nahi diya", "sunai nahi de raha", "awaz nahi aa rahi",
    "mujhe samajh nahi aaya", "mujhe kuch samajh nahi aaya", "dawai ka naam samajh nahi aaya",
    "repeat", "repeat please", "REPEAT", "say again", "say that again", "once more", "pardon", "come again", "louder", "slowly",
    "speak louder", "speak slowly", "zor se bolo", "dheere bolo", "zor se boliye",
    "दोबारा बताओ", "फिर से बोलो", "एक बार बोलो", "समझ नहीं आया", "समझ नही आया", "मुझे समझ नहीं आया", "रिपीट", "सुनाई नहीं दिया",
    "जोर से बोलो", "धीरे बोलिए",
]


@pytest.mark.parametrize("text", REPEAT_REPLIES)
def test_a_repeat_request_is_repeat_request(text):
    assert (label(text, BP), rule(text, BP)) == REPEAT, ascii(text)


def test_a_repeat_request_is_never_a_report_of_any_kind():
    for text in REPEAT_REPLIES:
        assert label(text, BP) not in ("reported_taken", "reported_not_taken"), ascii(text)


def test_samajh_nahi_aaya_is_a_repeat_request_not_a_not_taken_answer():
    assert (label("samajh nahi aaya"), rule("samajh nahi aaya")) == REPEAT
    assert (label("Mujhe samajh nahi aaya"), rule("Mujhe samajh nahi aaya")) == REPEAT
    # next to the real "no" answers, which are a different label
    for text in ("nahi", "nahi li", "abhi nahi", "no"):
        assert label(text) == "reported_not_taken"
        assert label(text) != label("samajh nahi aaya")


def test_the_negation_of_a_repeat_request_is_not_counted_as_a_negation():
    # "samajh nahi aaya" contains "nahi"; it must neither conflict with "le li" nor become R6
    assert rule("le li, samajh nahi aaya") == "R5_repeat"
    assert rule("samajh nahi aaya, le li") == "R5_repeat"
    assert rule("sunai nahi diya") == "R5_repeat"
    assert rule("awaz nahi aa rahi") == "R5_repeat"


def test_a_reply_with_a_repeat_request_is_never_saved_as_not_taken():
    # a final "not taken" must not come from a reply that also asks to hear the reminder again
    for text in ("nahi, dobara batao", "nahi, repeat", "no, say again", "abhi nahi, phir se bolo", "nahi li, samajh nahi aaya", "nahi li repeat"):
        assert (label(text), rule(text)) == REPEAT, ascii(text)


def test_a_repeat_request_with_a_taking_statement_is_still_only_a_repeat_request():
    assert rule("le li, dobara batao") == "R5_repeat"
    assert rule("dobara batao, le li") == "R5_repeat"
    assert rule("repeat, haan") == "R5_repeat"


def test_a_repeat_request_is_checked_before_the_extra_dose_words():
    # "phir bolo" and "dobara batao" contain the extra-dose words "phir" and "dobara"
    assert LX.find("extra_dose", prepare("phir bolo"))
    assert rule("phir bolo") == "R5_repeat"
    assert LX.find("extra_dose", prepare("dobara batao"))
    assert rule("dobara batao") == "R5_repeat"
    # the same words in a taking statement are a possible second dose
    assert rule("dobara le li") == "R7_other_time_or_dose"
    assert rule("phir se le li") == "R7_other_time_or_dose"


# ---------------------------------------------------------------------------
# R6: a negation that is not a recognised "not taken" answer
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "nahi pata", "pata nahi", "malum nahi", "yaad nahi", "mujhe nahi pata", "dawai nahi chahiye", "nahi hai", "dawai nahi hai",
        "nothing", "none", "never", "nahi hua", "kabhi nahi", "haan nahi", "yes no", "no problem", "yes no, ok",
        "chhoot gaya", "bhool gaya shayad", "chhoot gaya shayad", "mujhe nahi lagta",
        "पता नहीं", "याद नहीं", "नहीं पता", "दवा नहीं चाहिए",
    ],
)
def test_a_negation_that_is_not_a_clear_answer_is_unclear(text):
    assert (label(text), rule(text)) == NEGATION_OTHER, ascii(text)


def test_a_negation_anywhere_without_a_recognised_not_taken_answer_is_never_taken():
    for text in ("nahi pata, le li", "le li nahi pata", "le li, kabhi nahi", "nothing, le li", "le li without water", "le li bina"):
        assert label(text) != "reported_taken", ascii(text)


# ---------------------------------------------------------------------------
# R7: another time or day, the future, an extra dose, food, another medicine, a doubt, a described pill
# ---------------------------------------------------------------------------
OTHER_TIME_AND_DOSE_REPLIES = [
    # another time or day
    "kal le li", "Kal le li", "kal le li thi", "kal maine li", "subah le li", "dopahar mein le li", "shaam ko le li", "raat ko le li",
    "parso le li", "pichle hafte le li", "yesterday i took it", "I took it yesterday", "this morning i took it", "tonight i took it",
    "tab maine li", "tablet tab le li", "कल ले ली", "सुबह ले ली", "शाम को ले ली", "परसों मैंने ली", "तब मैंने ली",
    # the future or a habit
    "abhi lunga", "le lunga", "lunga", "baad mein lunga", "baad me le lunga", "thodi der mein lunga", "lena hai", "leni hai",
    "roz leta hoon", "roz le li", "har roz leta hoon", "daily le li", "every day i take it", "I will take it", "will take it later",
    "later", "lenge", "लूंगा", "बाद में लूंगा", "लेना है", "रोज लेता हूं", "le li, kal bhi lunga",
    # an extra dose or a quantity
    "dobara le li", "phir se le li", "fir le li", "do goli le li", "2 goli le li", "paanch goli le li", "dono goli le li", "teen tablet le li",
    "two tablets", "ek aur goli le li", "aur ek le li", "ek ya do goli le li", "aadhi goli le li", "thodi si le li", "double le li", "twice le li",
    "extra goli le li", "zyada le li", "do baar le li", "again took it", "I took two pills", "nayi goli le li",
    "दो गोली ले ली", "५ गोली ले ली", "दोबारा ले ली", "आधी गोली ले ली", "दोनों गोली ले ली", "डबल ले ली", "दूसरी गोली ले ली",
    # food, drink, money, other things people "take": next to a BARE taking phrase
    "chai le li", "Chai le li", "paani le li", "doodh le li", "khana le li", "lunch le li", "maine paise le li", "paisa le li", "rupaye le li",
    "chhutti le li", "salah le li", "coffee le li", "I took it with water", "चाय ले ली", "पानी ले ली", "मैंने पैसे ले ली",
    # another medicine than the reminder's
    "sugar wali le li", "sugar wale le li", "sugar ki goli le li", "sugar ka dawa le li", "sugar ke liye goli le li", "शुगर वाली ले ली", "शुगर की गोली ले ली",
    "BP wali le li, sugar wali bhi le li", "wali le li",
    # a doubt
    "shayad le li", "lagta hai le li", "I think I took it", "maybe i took it", "yaad hai le li", "mujhe pata hai le li", "शायद ले ली",
    # a pill described by colour or size
    "peeli goli le li", "chhoti wali le li", "safed goli li", "lal goli le li", "badi goli le li", "पीली गोली ले ली", "छोटी वाली ले ली",
]


@pytest.mark.parametrize("text", OTHER_TIME_AND_DOSE_REPLIES)
def test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear(text):
    assert (label(text, BP), rule(text, BP)) == OTHER_TIME_DOSE, ascii(text)


def test_kal_le_li_is_not_taken_for_todays_reminder():
    for text in ("Kal le li", "kal le li", "KAL LE LI", "kal maine dawai le li", "kal le li thi", "कल ले ली"):
        assert label(text) == "unclear", ascii(text)
        assert rule(text) == "R7_other_time_or_dose", ascii(text)


def test_a_reply_that_names_another_medicine_is_not_accepted_for_this_reminder():
    for reminder, text in (
        (BP, "sugar wali le li"), (BP, "sugar ki goli le li"), (BP, "sugar ke liye goli le li"), (BP, "thyroid wali dawai li"),
        ("sugar wali dawa", "BP wali le li"), ("sugar wali dawa", "BP ki goli le li"),
        ("बीपी वाली दवा", "शुगर वाली ले ली"),
    ):
        assert (label(text, reminder), rule(text, reminder)) == OTHER_TIME_DOSE, (reminder, ascii(text))


def test_a_reply_that_names_the_reminders_own_medicine_is_accepted():
    for reminder, text in (
        (BP, "BP wali le li"), (BP, "bp WALI le li"), (BP, "BP wali dawa le li"), (BP, "BP wali goli li"), (BP, "BP wale le li"),
        (BP, "BP ki goli le li"), (BP, "BP ka dawa le li"), (BP, "BP ke liye goli le li"), (BP, "maine BP wali goli li"),
        ("Subah ki BP wali dawa", "BP wali le li"), ("sugar wali dawa", "sugar wali le li"),
        ("बीपी वाली दवा", "बीपी वाली ले ली"),
        ("बीपी वाली दवा", "बीपी की गोली ले ली"),
    ):
        assert (label(text, reminder), rule(text, reminder)) == TAKEN, (reminder, ascii(text))


def test_a_generic_medicine_word_before_a_qualifier_names_no_medicine():
    for text in ("goli wali le li", "dawai ki goli le li", "dawai wali goli li", "goli ki dawa le li"):
        assert rule(text, BP) == "R8_taken", ascii(text)
        assert rule(text) == "R8_taken", ascii(text)


def test_without_a_reminder_a_reply_that_names_a_medicine_is_asked_again():
    # the classifier cannot confirm the name, so it does not accept it (the safe direction)
    for reminder in (None, ""):
        assert rule("BP wali le li", reminder) == "R7_other_time_or_dose"
        assert rule("sugar ki goli le li", reminder) == "R7_other_time_or_dose"
        assert rule("wali le li", reminder) == "R7_other_time_or_dose"
        # a reply that names none is not affected
        assert rule("le li", reminder) == "R8_taken"
        assert rule("goli le li", reminder) == "R8_taken"


def test_ki_ka_ke_are_qualifiers_only_when_a_medicine_word_follows():
    # "ke baad", "ki dukaan": ordinary words, not a medicine name
    assert rule("khane ke baad goli le li") == "R8_taken"
    assert rule("khane ke baad goli le li", BP) == "R8_taken"
    assert rule("neend ke baad goli le li", BP) == "R8_taken"
    assert rule("kal ke baad goli le li", BP) == "R7_other_time_or_dose"  # another day, by "kal"
    assert rule("sugar ke baad le li", BP) == "R8_taken"  # no medicine word follows "ke": not a name
    assert rule("sugar ke liye goli le li", BP) == "R7_other_time_or_dose"
    assert rule("sugar ki goli le li", BP) == "R7_other_time_or_dose"
    assert rule("sugar ka dawa le li", BP) == "R7_other_time_or_dose"


def test_food_blocks_a_bare_taking_phrase_but_not_one_that_names_the_medicine():
    assert rule("chai le li") == "R7_other_time_or_dose"
    assert rule("maine chai le li") == "R7_other_time_or_dose"
    assert rule("khane ke baad goli le li") == "R8_taken"
    assert rule("chai ke saath goli le li") == "R8_taken"
    assert rule("dawai chai ke saath le li") == "R8_taken"
    assert rule("paani ke saath tablet le li") == "R8_taken"
    assert rule("khana khane ke baad dawai li") == "R8_taken"
    assert rule("with water i took the pill") == "R8_taken"


def test_food_in_a_statement_without_a_taking_phrase_does_not_stop_another_statement():
    assert rule("maine khana kha liya, dawai le li") == "R8_taken"
    assert rule("maine khana kha liya aur dawai le li") == "R8_taken"
    assert rule("chai pi li, goli le li") == "R8_taken"
    # but the food statement itself is not about medicine
    assert rule("maine khana kha liya") == "R10_no_match"
    assert rule("chai pi li") == "R10_no_match"
    # and a taking phrase beside food in ITS statement is stopped, even next to a good one
    assert rule("chai le li, goli le li") == "R7_other_time_or_dose"


def test_the_stage_1_limits_that_stay_and_are_asked_again():
    assert rule("BP ki goli tab le li", BP) == "R7_other_time_or_dose"  # "tab" is "then", so it blocks
    assert rule("108mg", BP) == "R1_help"  # the number 108 is the ambulance number
    assert rule("2goli le li") == "R7_other_time_or_dose"  # a digit against a letter is two words
    assert rule("1goli le li") == "R8_taken"


# ---------------------------------------------------------------------------
# R8: a clear taking statement
# ---------------------------------------------------------------------------
TAKEN_REPLIES = [
    "le li", "Le li", "LE LI", "le   li", "leli", "le liya", "maine li", "maine liya", "maine lia", "mene li", "main ne li", "le chuka", "le chuki",
    "maine dawai le li", "maine goli li", "dawai le li", "dawai le li hai", "goli khayi", "goli kha li", "dawa kha liya", "dawai pi li", "tablet li",
    "tablet le li", "capsule le li", "syrup pi li", "maine dawai le li hai", "maine apni dawai le li", "dawai le li ji", "took the tablet",
    "ले ली", "लेली", "मैंने ली", "मैंने लिया", "मैंने दवा ले ली", "दवा खा ली है", "गोली खा ली", "गोली ली", "टेबलेट ले ली", "ले चुका",
    "I took it", "took the pill", "took pills", "I have taken it", "taken it", "already took", "already taken", "ive taken",
    "tablet ली", "गोली li", "maine ले ली", "दवा le li",
    "haan, le li", "haan le li", "haan ji le li", "ji haan, le li", "yes, I took it", "ok, le li", "theek hai, le li", "haan haan le li",
    "abhi le li", "abhi abhi le li", "aaj le li", "le li ji", "le li, ok", "le li. haan", "le li!!!", "le li...", "le li।",
    "pehle hi le li", "le li thi", "wapas le li hai",
    "Khane ke baad goli le li", "khana khane ke baad dawai li", "khana kha liya, dawai le li",
]


@pytest.mark.parametrize("text", TAKEN_REPLIES)
def test_a_clear_taking_statement_is_reported_taken(text):
    assert (label(text, BP), rule(text, BP)) == TAKEN, ascii(text)
    assert (label(text), rule(text)) == TAKEN, ascii(text)


def test_bp_wali_le_li_is_taken_when_bp_is_the_reminder():
    assert (label("BP wali le li", BP), rule("BP wali le li", BP)) == TAKEN
    assert (label("BP wali le li", "Subah ki BP wali dawa"), rule("BP wali le li", "Subah ki BP wali dawa")) == TAKEN


def test_a_bare_li_or_liya_or_kha_liya_is_not_a_taking_statement():
    for text in ("li", "liya", "lia", "kha li", "kha liya", "khayi", "khaya", "ho gaya", "took", "taken", "le", "pi li"):
        assert rule(text) == "R10_no_match", ascii(text)
        assert label(text) == "unknown", ascii(text)


def test_a_misspelling_that_is_not_listed_is_never_guessed_into_taken():
    for text in ("maien li", "mane li", "maine il", "goli ly", "goli lu", "maine ly", "goli leila", "le il", "le l1", "lee il"):
        assert label(text) != "reported_taken", ascii(text)


# ---------------------------------------------------------------------------
# R9: a bare yes is never a report. "haan" can mean "yes, I hear you".
# ---------------------------------------------------------------------------
YES_WORDS = [
    "haan", "ha", "haanji", "ji", "jee", "yes", "yeah", "yep", "yup", "yea", "ok", "okay", "theek", "thik", "hai", "hain", "accha", "achha", "achcha",
    "sahi", "sure", "bilkul", "alright", "han", "hanji",
    "हां", "हाँ", "हा", "हांजी", "जी", "ठीक", "है", "हैं", "अच्छा", "सही", "ओके", "यस", "येस", "बिल्कुल", "बिलकुल", "श्योर",
    "theek hai", "thik hai", "ठीक है", "ok ji", "okay ji",
]


@pytest.mark.parametrize("text", YES_WORDS)
def test_a_yes_word_alone_is_unclear_never_a_report(text):
    assert (label(text), rule(text)) == AMBIGUOUS_YES, ascii(text)


@pytest.mark.parametrize("text", YES_WORDS)
def test_a_yes_word_repeated_stretched_or_punctuated_is_still_unclear(text):
    for variant in (
        f"{text} {text}", f"{text} {text} {text}", f"{text}, {text}", f"{text},{text}", f"{text}!", f"{text}!!!", f"{text}...", f"{text}.", f"{text}।",
        f"  {text}  ", f"{text.upper()}",
    ) + ((f"{text}{text[-1]}{text[-1]}",) if text.isascii() else ()):
        assert (label(variant), rule(variant)) == AMBIGUOUS_YES, ascii(variant)


@pytest.mark.parametrize(
    "text",
    [
        "haan ji", "ji haan", "haan haan ji", "haan to", "haan toh", "yes please", "ok please", "ji please", "bilkul haan", "haan bilkul", "theek hai ji",
        "haan haan haan haan haan", "yes yes yes", "ok ok ok", "haaaan", "okkkk", "yesss", "haan, haan, haan", "हां जी", "जी हां", "हां हां", "हां तो", "जी बिल्कुल",
    ],
)
def test_a_yes_with_fillers_or_stretching_is_unclear(text):
    assert (label(text), rule(text)) == AMBIGUOUS_YES, ascii(text)


def test_a_bare_haan_is_never_reported_taken_in_any_spelling_or_reminder():
    for reminder in (None, BP, "sugar wali dawa"):
        for text in ("haan", "Haan", "HAAN", "haan!", "haanji", "han", "हां", "हाँ", "हा", "ha", "yes", "ok", "theek hai", "ji"):
            assert label(text, reminder) != "reported_taken", (reminder, ascii(text))


def test_a_yes_with_other_words_is_not_a_bare_yes():
    assert rule("aaj mausam accha hai") == "R10_no_match"  # "accha" and "hai" are yes-words, "aaj mausam" are not
    assert rule("haan mausam") == "R10_no_match"
    assert rule("haan hmm") == "R10_no_match"
    assert rule("sure thing buddy") == "R10_no_match"


# ---------------------------------------------------------------------------
# R10: nothing recognised
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "hmm", "hmmm", "asdf", "qwerty", "aaj mausam accha hai", "\U0001F44D", "\U0001F600\U0001F600", "\U0001F44D\U0001F3FD", "!!!", "...", "?!" if False else ",,,", "12345",
        "li", "liya", "kha liya", "ho gaya", "dawai", "goli", "tablet", "doctor", "khana", "chai pi li", "maine khana kha liya", "namaste", "dhanyavad", "thank you", "good", "hello",
        "aur", "aur aur", "par", "but", "and", "ya", "-", "(", "@#$%", "सास", "नमस्ते", "ह्म्म",
        "", " ", "\n", "\t \n",
    ],
)
def test_nothing_recognised_is_unknown(text):
    assert (label(text), rule(text)) == NO_MATCH, ascii(text)


# ---------------------------------------------------------------------------
# The order of the ladder: a reply that matches two rules gets the higher one
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text,higher",
    [
        ("madad kya", "R1_help"),  # R1 over R2
        ("kya le li, nahi li", "R2_question"),  # R2 over R3
        ("le li, nahi li", "R3_conflict"),  # R3 over R4 (the second statement is also a clear "not taken")
        ("le li, nahi pata", "R3_conflict"),  # R3 over R6
        ("kal le li, nahi li", "R3_conflict"),  # R3 over R7
        ("le li, nahi li, dobara batao", "R3_conflict"),  # R3 over R5
        ("dobara batao, nahi pata", "R5_repeat"),  # R5 over R6
        ("dobara batao, kal le li", "R5_repeat"),  # R5 over R7
        ("dobara batao, le li", "R5_repeat"),  # R5 over R8
        ("kal nahi pata", "R6_negation_other"),  # R6 over R7
        ("nahi pata, le li", "R3_conflict"),
        ("kal le li", "R7_other_time_or_dose"),  # R7 over R8
        ("chai le li", "R7_other_time_or_dose"),
        ("shayad haan", "R7_other_time_or_dose"),  # R7 over R9
        ("nahi li, haan", "R4_not_taken"),  # R4 over R9
        ("le li, haan", "R8_taken"),  # R8 over R9
        ("haan hmm", "R10_no_match"),
    ],
)
def test_the_higher_rule_wins(text, higher):
    assert rule(text) == higher, ascii(text)


def test_rule_4_sits_above_rule_8_a_negative_answer_never_reaches_the_taking_rule():
    # every reply with a negation (not part of a repeat request) is decided at R6 or above
    for text in ("nahi li", "maine nahi li", "I havent taken it", "nahi le li", "dawai nahi li", "didnt take it", "not taken", "nahi pata li"):
        assert RULE_IDS.index(rule(text)) < RULE_IDS.index("R8_taken"), ascii(text)
        assert label(text) != "reported_taken"


def test_rule_2_sits_above_rule_8_a_question_never_reaches_the_taking_rule():
    for text in ("maine li kya", "le li?", "did i take it", "li ya nahi"):
        assert rule(text) == "R2_question", ascii(text)


def test_rule_7_sits_above_rule_8_so_kal_le_li_is_not_taken():
    for text in ("kal le li", "abhi lunga le li", "roz le li", "do goli le li", "sugar wali le li", "shayad le li", "peeli goli le li"):
        assert rule(text, BP) == "R7_other_time_or_dose", ascii(text)


# ---------------------------------------------------------------------------
# Clauses: statements are cut at punctuation and joining words, and each one is judged alone
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("joiner", [",", ";", ":", ".", "!", "|", DANDA, " aur ", " par ", " lekin ", " but ", " and ", " magar ", " pr ", " kyunki ", " jabki "])
def test_a_clause_break_between_a_taken_and_a_not_taken_statement_gives_a_conflict(joiner):
    assert rule("maine dawai le li" + joiner + " nahi li") == "R3_conflict"
    assert rule("nahi li" + joiner + " maine dawai le li") == "R3_conflict"


@pytest.mark.parametrize("joiner", [",", ";", " aur ", " par ", " lekin ", " but ", " and "])
def test_two_agreeing_statements_stay_one_answer(joiner):
    assert rule("nahi li" + joiner + " bhool gaya") == "R4_not_taken"
    assert rule("le li" + joiner + " dawai le li") == "R8_taken"


def test_a_comma_between_the_words_of_a_phrase_splits_the_phrase_and_nothing_is_recorded():
    assert rule("le, li") == "R10_no_match"
    assert rule("le . li") == "R10_no_match"
    assert rule("nahi, li") == "R4_not_taken"  # the bare "nahi" statement still counts; "li" alone says nothing


def test_a_hyphen_or_a_slash_does_not_split_a_phrase():
    assert rule("le-li") == "R8_taken"
    assert rule("nahi-li") == "R4_not_taken"


def test_a_line_break_does_not_split_a_statement():
    assert rule("le li\nnahi li") == "R3_conflict"  # one statement that says both
    assert rule("le\nli") == "R8_taken"


def test_help_question_unsure_and_extra_dose_are_searched_in_the_whole_reply_before_splitting():
    # "ya nahi" and "ek aur" contain a joining word; cutting at it would lose them
    assert rule("maine li ya nahi") == "R2_question"
    assert rule("ek aur goli le li") == "R7_other_time_or_dose"
    assert rule("aur ek le li") == "R7_other_time_or_dose"
    assert rule("ek ya do goli le li") == "R7_other_time_or_dose"
    assert rule("le li, shayad") == "R7_other_time_or_dose"  # unsure in another statement still blocks
    assert rule("shayad, le li") == "R7_other_time_or_dose"
    assert rule("le li, par madad") == "R1_help"


def test_a_not_taken_reply_that_is_unsure_or_names_a_dose_is_not_a_final_not_taken():
    assert rule("nahi li shayad") == "R6_negation_other"
    assert rule("nahi li, shayad") == "R6_negation_other"
    assert rule("pata nahi li") == "R6_negation_other"
    assert rule("do goli nahi li") == "R6_negation_other"
    assert rule("nahi, ek aur goli") == "R6_negation_other"


CLAUSE_BREAKS_INSIDE_AN_ENTRY = (", ", " . ", "; ", DANDA + " ", " ! ")


def multiword_entries(list_name):
    return sorted(entry for entry in getattr(LX, list_name).phrases if len(entry) >= 2)


def texts_with_a_break_inside(entry):
    """The entry typed with a clause break between two of its words, at every position."""
    for cut in range(1, len(entry)):
        for splitter in CLAUSE_BREAKS_INSIDE_AN_ENTRY:
            yield " ".join(entry[:cut]) + splitter + " ".join(entry[cut:])


def test_every_multiword_help_entry_is_found_even_when_a_clause_break_sits_inside_it():
    # "mar, rahi" and "doctor, bulaiye": help is searched in the whole reply, not clause by clause
    entries = multiword_entries("help")
    assert len(entries) > 100  # the real list, not a handful
    problems = []
    for entry in entries:
        for text in texts_with_a_break_inside(entry):
            if rule(text, BP) != "R1_help":
                problems.append((ascii(text), rule(text, BP)))
    assert not problems, problems[:5]


def test_every_multiword_question_entry_is_found_even_when_a_clause_break_sits_inside_it():
    entries = multiword_entries("question")
    assert len(entries) >= 10
    problems = []
    for entry in entries:
        for text in texts_with_a_break_inside(entry):
            if rule("maine dawai le li " + text, BP) not in ("R2_question", "R1_help"):
                problems.append((ascii(text), rule("maine dawai le li " + text, BP)))
    assert not problems, problems[:5]


def test_every_multiword_extra_dose_entry_blocks_taken_even_when_a_clause_break_sits_inside_it():
    entries = multiword_entries("extra_dose")
    assert len(entries) > 1000
    problems = []
    for entry in entries:
        for text in texts_with_a_break_inside(entry):
            reply = "maine dawai le li, " + text
            if rule(reply, BP) not in ("R7_other_time_or_dose", "R1_help", "R2_question"):
                problems.append((ascii(reply), rule(reply, BP)))
    assert not problems, problems[:5]


def test_an_extra_dose_entry_that_contains_a_joining_word_is_found_whole():
    # the joining word is cut out of every statement, so only the whole-reply search can see these
    entries = [entry for entry in multiword_entries("extra_dose") if set(entry) & set(LX.conjunctions.single_words)]
    assert len(entries) >= 4  # "aur li", "aur le", "ek aur", "aur ek"
    for entry in entries:
        for reminder in (BP, None):
            assert rule("maine dawai le li, " + " ".join(entry), reminder) == "R7_other_time_or_dose", ascii(entry)
            assert rule(" ".join(entry) + ", maine dawai le li", reminder) == "R7_other_time_or_dose", ascii(entry)


def test_a_repeat_request_in_a_later_statement_still_stops_a_not_taken():
    # the repeat words are found in any statement, so a "nahi li" in the first statement is not final
    for text in ("nahi li, dobara batao", "nahi li, phir se bolo", "abhi nahi, samajh nahi aaya"):
        assert rule(text, BP) == "R5_repeat", ascii(text)


def test_a_negation_and_a_forgot_phrase_in_one_statement_agree_on_not_taken():
    # "nahi li bhool gaya" says the same thing twice; it is not a conflict (with no negation it is one: R3)
    for text in ("nahi li bhool gaya", "bhool gaya nahi li", "maine dawai nahi li bhool gaya", "dawai nahi li bhool gayi", "i forgot, i did not take it"):
        assert rule(text, BP) == "R4_not_taken", ascii(text)
    assert rule("forgot to take it", BP) == "R3_conflict"


def test_the_everyday_words_of_the_reminder_are_not_medicine_names():
    # Reminder "BP ki goli": "bp" is the name. "ki" and "goli" are everyday words, so a dangling
    # "ki wali" names no medicine and is asked again, while "goli wali" and "BP wali" are accepted.
    for text, reminder, expected in (
        ("ki wali le li", "BP ki goli", "R7_other_time_or_dose"),
        ("ke liye wali le li", "BP ke liye goli", "R7_other_time_or_dose"),
        ("wali wali le li", "BP wali dawa", "R7_other_time_or_dose"),
        ("goli wali le li", "BP ki goli", "R8_taken"),
        ("BP wali le li", "BP ki goli", "R8_taken"),
        ("dawa wali le li", "BP wali dawa", "R8_taken"),
    ):
        assert rule(text, reminder) == expected, (ascii(text), ascii(reminder))


def test_a_yes_word_next_to_an_unrelated_statement_is_not_an_ambiguous_yes():
    # R9 is "only yes-words": EVERY statement must be a yes-word statement
    for text in ("haan, mausam", "mausam, haan", "haan, ok, mausam"):
        assert rule(text, BP) == "R10_no_match", ascii(text)
    for text in ("haan, theek hai", "ji, ok", "haan aur ok"):
        assert rule(text, BP) == "R9_ambiguous_yes", ascii(text)


# ---------------------------------------------------------------------------
# The same answer however it is typed (the reminder-row invariance of the plan, section 10)
# ---------------------------------------------------------------------------
def with_extra_spaces(text):
    return "  " + text.replace(" ", " \t  ") + " \n"


def with_invisible_characters(text):
    pieces = []
    for ch in text:
        pieces.append(ch)
        if ch != " ":
            pieces.append(ZWJ if len(pieces) % 2 else ZWNJ)
    return BOM + "".join(pieces).replace(" ", ZWJ + " " + LRM) + ZWJ


FULL_WIDTH_TABLE = {code: code + 0xFEE0 for code in range(0x21, 0x7F)}
FULL_WIDTH_TABLE[ord(" ")] = 0x3000


def with_full_width_latin(text):
    return text.translate(FULL_WIDTH_TABLE)


TRANSFORMS = {
    "upper": str.upper,
    "lower": str.lower,
    "extra_spaces": with_extra_spaces,
    "exclamation": lambda t: t + "!!",
    "dots": lambda t: t + "...",
    "danda": lambda t: t + " " + DANDA,
    "double_danda": lambda t: t + DANDA + DANDA,
    "nfc": lambda t: unicodedata.normalize("NFC", t),
    "nfd": lambda t: unicodedata.normalize("NFD", t),
    "nfkc": lambda t: unicodedata.normalize("NFKC", t),
    "nfkd": lambda t: unicodedata.normalize("NFKD", t),
    "invisible": with_invisible_characters,
    "full_width": with_full_width_latin,
}


@pytest.mark.parametrize("transform", list(TRANSFORMS))
@pytest.mark.parametrize("text,reminder,expected_label,expected_rule", PHRASE_TABLE, ids=[row[0] for row in PHRASE_TABLE])
def test_a_table_row_gives_the_same_answer_however_it_is_typed(transform, text, reminder, expected_label, expected_rule):
    typed = TRANSFORMS[transform](text)
    result = classify(typed, reminder)
    assert (result.label, result.rule_id) == (expected_label, expected_rule), ascii(typed)


def test_the_unicode_forms_of_the_table_rows_really_differ_from_the_original():
    # a guard for this test file: the transforms must change something, or the tests above prove nothing
    changed = {name: 0 for name in TRANSFORMS}
    for text, *_ in PHRASE_TABLE:
        for name, transform in TRANSFORMS.items():
            changed[name] += transform(text) != text
    for name in ("upper", "extra_spaces", "exclamation", "dots", "danda", "double_danda", "invisible", "full_width"):
        assert changed[name] > 30, name
    assert changed["nfd"] >= 2 and changed["nfc"] >= 1  # the rows with an accent or a one-piece letter
    assert changed["nfkd"] >= 2


def test_devanagari_digits_are_ordinary_digits():
    assert rule("२ goli le li") == rule("2 goli le li") == "R7_other_time_or_dose"  # "2 goli": a quantity
    assert rule("३ गोली ले ली") == "R7_other_time_or_dose"
    assert rule("५गोली ले ली") == "R7_other_time_or_dose"  # a digit typed against a letter
    assert rule("१०८") == rule("108") == "R1_help"
    assert rule("११२") == rule("112") == "R1_help"
    assert rule("१ गोली ले ली") == rule("1 goli le li") == "R8_taken"  # one pill is the normal dose


def test_a_digit_typed_against_a_letter_is_two_words():
    assert rule("2goli le li") == rule("2 goli le li") == "R7_other_time_or_dose"
    assert rule("goli2 le li") == rule("goli 2 le li")
    assert rule("500rupaye le li") == "R7_other_time_or_dose"  # money, next to a bare taking phrase


def test_a_pill_described_by_colour_or_size_is_not_taken():
    for text in ("peeli goli le li", "gol goli le li", "kali goli le li", "badi wali le li"):
        assert rule(text) == "R7_other_time_or_dose", ascii(text)


def test_nukta_and_candrabindu_variants_give_the_same_answer():
    ka = chr(0x0916)  # kha
    pha = chr(0x092B)
    ja = chr(0x091C)
    dda = chr(0x0921)
    base_kha = "दवा " + ka + "ा ली"  # dawa kha li
    assert rule(base_kha) == rule(base_kha.replace(ka, ka + NUKTA)) == "R8_taken"
    base_phir = pha + "िर से बोलो"  # phir se bolo
    assert rule(base_phir) == rule(base_phir.replace(pha, pha + NUKTA)) == "R5_repeat"
    base_zyada = ja + "्यादा गोली ले ली"  # zyada goli le li
    assert rule(base_zyada) == rule(base_zyada.replace(ja, ja + NUKTA)) == "R7_other_time_or_dose"
    base_dhadkan = "ध" + dda + "कन तेज"  # dhadkan tez (the nukta sits on dda)
    assert rule(base_dhadkan) == rule(base_dhadkan.replace(dda, dda + NUKTA)) == "R1_help"
    # the one-piece letters decompose to letter + nukta in NFD and are folded the same way
    one_piece = "दवा ख़ा ली"  # dawa (kha with a dot, one piece) li
    assert rule(one_piece) == rule(unicodedata.normalize("NFD", one_piece)) == "R8_taken"


def test_the_two_spellings_of_haan_are_the_same_yes():
    for text in ("हाँ", "हां", "हा" + CANDRABINDU, "हा" + ANUSVARA):
        assert (label(text), rule(text)) == AMBIGUOUS_YES, ascii(text)
    for text in ("हाँ, ले ली", "हां, ले ली"):
        assert (label(text), rule(text)) == TAKEN, ascii(text)


def test_saans_with_and_without_the_candrabindu_are_help_but_saas_alone_is_not():
    saans_dot = "सांस"  # saans, with the plain dot
    saans_moon = "साँस"  # saans, with the moon-dot
    saas = "सास"  # saas (mother-in-law): no dot, never guessed to be breath
    assert rule(saans_dot) == rule(saans_moon) == "R1_help"
    assert rule(saas) == "R10_no_match"


def test_a_zero_width_joiner_inside_or_beside_a_word_changes_nothing():
    for text, expected in (
        ("le" + ZWJ + " li", "R8_taken"), ("le " + ZWNJ + "li", "R8_taken"), ("n" + ZWJ + "ahi li", "R4_not_taken"),
        (BOM + "le li", "R8_taken"), ("le li" + LRM, "R8_taken"), ("ma" + ZWJ + "ine dawai le li", "R8_taken"),
        ("ले" + ZWJ + " ली", "R8_taken"), ("नहीं" + ZWNJ + " ली", "R4_not_taken"),
        ("ह" + ZWJ + "ाँ", "R9_ambiguous_yes"),
    ):
        assert rule(text) == expected, ascii(text)


def test_mixed_hindi_and_english_in_one_reply():
    for text, expected in (
        ("tablet ली", "R8_taken"), ("गोली li", "R8_taken"), ("maine दवा le li", "R8_taken"),
        ("BP wali गोली ले ली", "R8_taken"), ("नहीं li", "R4_not_taken"),
        ("nahi ली", "R4_not_taken"), ("I took it कल", "R7_other_time_or_dose"), ("kal ले ली", "R7_other_time_or_dose"),
        ("हाँ, nahi", "R3_conflict"), ("madad करो", "R1_help"), ("सुबह le li", "R7_other_time_or_dose"),
    ):
        assert rule(text, BP) == expected, ascii(text)


def test_full_width_letters_and_punctuation_are_ordinary_letters():
    assert rule(with_full_width_latin("le li")) == "R8_taken"
    assert rule(with_full_width_latin("nahi li")) == "R4_not_taken"
    assert rule(with_full_width_latin("kya?")) == "R2_question"
    assert rule("le li" + FULL_WIDTH_QUESTION_MARK) == "R2_question"
    assert rule(with_full_width_latin("BP wali le li"), BP) == "R8_taken"


# ---------------------------------------------------------------------------
# Speed: a 5,000-character reply (the form allows 300) is classified in milliseconds, and nothing
# in classify() can be trapped by a pathological text. The limit below is generous: the real time
# is a few milliseconds.
# ---------------------------------------------------------------------------
LONG_REPLIES = {
    "letters": ("a" * 5000, "R10_no_match"),
    "le_li": ("le li " * 834, "R8_taken"),
    "le_li_clauses": ("le li, " * 715, "R8_taken"),
    "nahi": ("nahi " * 1000, "R4_not_taken"),
    "conflict": ("le li, nahi li, " * 320, "R3_conflict"),
    "commas": ("," * 5000, "R10_no_match"),
    "question_marks": ("?" * 5000, "R2_question"),
    "joiners": (ZWJ * 5000, "R10_no_match"),
    "combining_marks": ("a" + chr(0x0301) * 5000, "R10_no_match"),
    "devanagari_marks": (chr(0x0915) + (chr(0x0951) + chr(0x0952) + chr(0x093C) + chr(0x0941)) * 1250, "R10_no_match"),
    "emoji": ("\U0001F600" * 5000, "R10_no_match"),
    "goli": ("goli " * 1000, "R10_no_match"),
    "numbers": ("do " * 1666, "R10_no_match"),
    "ke_liye": ("ke liye " * 625, "R10_no_match"),
    "ek_aur": ("ek aur " * 714, "R7_other_time_or_dose"),
    "yes": ("haan " * 1000, "R9_ambiguous_yes"),
    "help_at_the_end": ("hmm " * 1200 + "madad", "R1_help"),
    "taken_after_noise": ("hmm " * 1200 + "le li", "R8_taken"),
    "negation_then_take_verbs": ("nahi " * 600 + "li " * 400, "R4_not_taken"),
    "negation_before_taken": ("nahi " * 600 + "le li " * 400, "R3_conflict"),
    "mixed": (("le li kal nahi madad kya haan dobara " * 140)[:5000], "R1_help"),
    "repeat_phrase": ("samajh nahi aaya " * 300, "R5_repeat"),
    "other_medicine": ("sugar wali " * 450, "R7_other_time_or_dose"),
}


@pytest.mark.parametrize("name", list(LONG_REPLIES))
def test_a_5000_character_reply_is_classified_quickly(name):
    text, expected = LONG_REPLIES[name]
    assert len(text) >= 4000
    classify("warm up")
    started = time.perf_counter()
    result = classify(text, BP)
    elapsed = time.perf_counter() - started
    assert elapsed < 1.0, f"{name}: {elapsed:.3f} s"
    assert result.rule_id == expected, name


def test_many_short_replies_are_classified_quickly():
    started = time.perf_counter()
    for _ in range(40):
        for text, reminder, *_ in PHRASE_TABLE:
            classify(text, reminder)
    elapsed = time.perf_counter() - started
    assert elapsed < 5.0, f"{40 * len(PHRASE_TABLE)} replies took {elapsed:.2f} s"


def test_the_time_grows_in_a_straight_line_with_the_length():
    # no pattern that blows up: 10 times the text must not take 100 times as long (generous bounds)
    small = "le li, nahi li, kal le li, do goli, haan " * 20
    large = small * 10
    classify("warm up")

    def best_of(text, runs=5):
        best = None
        for _ in range(runs):
            started = time.perf_counter()
            classify(text)
            elapsed = time.perf_counter() - started
            best = elapsed if best is None else min(best, elapsed)
        return best

    assert best_of(large) < max(best_of(small) * 60, 0.05)


RELATIVE_SPEED_CASES = ("letters", "le_li", "conflict", "goli", "ke_liye", "ek_aur", "yes", "mixed", "emoji", "commas")


def test_classifying_costs_about_as_much_as_cleaning_the_text():
    # Independent of how fast the computer is: searching the lists must not cost many times more
    # than the cleaning that comes first (really it costs 1 to 5 times as much). A search that
    # compares every phrase of a list at every word would fail this.
    def best_of(function, text, runs=5):
        best = None
        for _ in range(runs):
            started = time.perf_counter()
            function(text)
            elapsed = time.perf_counter() - started
            best = elapsed if best is None else min(best, elapsed)
        return best

    for name in RELATIVE_SPEED_CASES:
        text, _ = LONG_REPLIES[name]
        classify(text, BP)
        prepare(text)  # warm up both
        cleaning = best_of(prepare, text)
        classifying = best_of(lambda value: classify(value, BP), text)
        assert classifying < cleaning * 20 + 0.002, f"{name}: cleaning {cleaning * 1000:.1f} ms, classifying {classifying * 1000:.1f} ms"


# ---------------------------------------------------------------------------
# No hidden state, and a yes-word inside a longer statement is not a yes answer
# ---------------------------------------------------------------------------
def test_classify_keeps_no_state_between_calls():
    # The only mutable container in the module is the Stage 1 translation table; it is never changed.
    mutable = {name for name, value in vars(intent).items() if not name.startswith("__") and isinstance(value, (list, dict, set, bytearray))}
    assert mutable == {"_DELETE"}
    table_before = dict(intent._DELETE)
    answers = [classify(text, BP) for text in ("le li", "nahi li", "madad", "haan", "kal le li") * 20]
    assert dict(intent._DELETE) == table_before
    assert answers[:5] == [classify(text, BP) for text in ("le li", "nahi li", "madad", "haan", "kal le li")]
    assert answers[:5] == answers[-5:]


def test_a_yes_word_inside_a_longer_statement_does_not_conflict_with_a_plain_no():
    # "haan, nahi" says yes and no (R3). "haan mausam, nahi": the first statement is not a yes answer,
    # so the plain "nahi" stands (R4). "ji nahi" is "no, sir": ji is also a polite filler, not a yes.
    for text in ("haan mausam, nahi", "nahi, haan mausam", "haan ok mausam, nahi", "ji, nahi"):
        assert rule(text, BP) == "R4_not_taken", ascii(text)
    for text in ("haan, nahi", "ok, nahi", "haan theek hai, nahi"):
        assert rule(text, BP) == "R3_conflict", ascii(text)
