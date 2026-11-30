"""Milestone 4, Stage 2: the safety of the classifier against the approved word lists.

tests/test_intent.py checks the answers for chosen replies. This file checks the PROPERTIES that
must hold for every word of lexicon.py, so that no word can be forgotten:

    1. SAFETY      reported_taken is impossible while a higher-priority blocker is present: a help,
                   question, negation, forgot / missed, unsure, extra-dose, future, other-time or
                   described-pill word anywhere in the reply; food next to a bare taking phrase;
                   another medicine. Every word of every blocking list is tried against many taking
                   phrases in many positions (exhaustive), then 30,000 random replies are checked
                   against an independent oracle (fixed seed, so a failure repeats).
    2. COVERAGE    every approved entry of every list (and every spelling the lexicon says is "also
                   approved but not written out") is used in at least one test sentence that the
                   classifier answers as expected; for the lists that change an answer, the same
                   sentence without the entry gives a different answer.
    3. NO GUESSING a typed word that is not listed (one letter missing) never becomes "taken".

Needs no database and no web server. Devanagari is real text (UTF-8); easily lost characters are
written with chr().
"""

import itertools
import random

import pytest

from app.services import lexicon
from app.services.intent import RULE_IDS, RULE_LABELS, classify, get_lexicon, phrase_tokens, prepare

LX = get_lexicon()
BP = "BP wali dawa"
BP_DEVANAGARI = "बीपी वाली दवा"
DEVANAGARI_FIRST, DEVANAGARI_LAST = chr(0x0900), chr(0x097F)


def is_devanagari(entry):
    return any(DEVANAGARI_FIRST <= ch <= DEVANAGARI_LAST for ch in entry)


def rule(text, reminder=None):
    return classify(text, reminder).rule_id


def found(name, text):
    return LX.find(name, prepare(text))


# ---------------------------------------------------------------------------
# 1. SAFETY: nothing that blocks "taken" lets a taking phrase through
# ---------------------------------------------------------------------------
# Taking phrases of every kind: Hindi, English, Devanagari, a medicine word with an ending, mixed scripts.
TAKING_PHRASES = [
    "le li", "maine li", "maine dawai le li", "goli li", "dawai kha li", "tablet le liya", "I took it", "have taken", "ले ली",
    "मैंने दवा ले ली", "गोली खा ली", "tablet ली",
]

BLOCKING_LISTS = {
    "help": lexicon.HELP_PHRASES,
    "question": lexicon.QUESTION_PHRASES,
    "negations": lexicon.NEGATIONS,
    "forgot": lexicon.FORGOT_PHRASES,
    "missed": lexicon.MISSED_PHRASES,
    "other_time": lexicon.OTHER_TIME_WORDS,
    "future": lexicon.FUTURE_PHRASES,
    "unsure": lexicon.UNSURE_WORDS,
    "descriptors": lexicon.DESCRIPTOR_WORDS,
}

ARRANGEMENTS = (
    lambda taken, blocker: f"{blocker} {taken}",
    lambda taken, blocker: f"{taken} {blocker}",
    lambda taken, blocker: f"{taken}, {blocker}",
    lambda taken, blocker: f"{blocker}, {taken}",
    lambda taken, blocker: f"{taken} aur {blocker}",
)


def test_every_taking_phrase_alone_is_reported_taken_so_the_tests_below_are_not_empty():
    for taken in TAKING_PHRASES:
        assert found("taken", taken), taken
        assert rule(taken) == "R8_taken", taken
        for neutral in ("haan", "ji", "mausam", "abhi", "haan ji"):
            assert rule(f"{neutral} {taken}") == "R8_taken", (neutral, taken)
            assert rule(f"{taken} {neutral}") == "R8_taken", (neutral, taken)
            assert rule(f"{neutral}, {taken}") == "R8_taken", (neutral, taken)


@pytest.mark.parametrize("name", list(BLOCKING_LISTS))
def test_no_word_of_a_blocking_list_lets_a_taking_phrase_become_reported_taken(name):
    entries = BLOCKING_LISTS[name]
    assert entries
    tried = 0
    failures = []
    for taken, entry in itertools.product(TAKING_PHRASES, entries):
        for arrange in ARRANGEMENTS:
            text = arrange(taken, entry)
            tried += 1
            result = classify(text, BP)
            if result.label == "reported_taken":
                failures.append(text)
    assert tried == len(TAKING_PHRASES) * len(entries) * len(ARRANGEMENTS)
    assert not failures, f"{name}: {len(failures)} replies became reported_taken, for example {[ascii(f) for f in failures[:5]]}"


def test_no_extra_dose_phrase_lets_a_taking_phrase_become_reported_taken():
    # 1,400+ entries (a number from 2 to 10 in front of every medicine word, ...): a smaller set of
    # taking phrases and positions, but every entry
    entries = lexicon.EXTRA_DOSE_WORDS
    assert len(entries) > 1000
    failures = []
    for taken, entry in itertools.product(TAKING_PHRASES[::3], entries):
        for arrange in (ARRANGEMENTS[0], ARRANGEMENTS[1], ARRANGEMENTS[4]):
            text = arrange(taken, entry)
            if classify(text, BP).label == "reported_taken":
                failures.append(text)
    assert not failures, f"{len(failures)} replies became reported_taken, for example {[ascii(f) for f in failures[:5]]}"


def test_the_reply_is_never_taken_when_a_negation_sits_between_or_inside_the_taking_words():
    # a negation anywhere in the same statement, before, between or after the words of the phrase
    for entry in lexicon.NEGATIONS:
        for text in (
            f"maine {entry} li", f"maine {entry} le li", f"le {entry} li", f"{entry} le li", f"le li {entry}", f"{entry} maine li",
            f"goli {entry} li", f"{entry} goli li", f"goli li {entry}", f"i {entry} took it", f"took {entry} it", f"took it {entry}",
        ):
            assert classify(text, BP).label != "reported_taken", ascii(text)


def test_a_negated_taking_phrase_is_never_taken_whatever_else_is_added():
    for entry in lexicon.NEGATIONS:
        for text in (f"{entry} le li, haan", f"haan, {entry} le li", f"ji {entry} le li", f"{entry} le li ji", f"{entry} le li, ok"):
            assert classify(text, BP).label != "reported_taken", ascii(text)


# ---------------------------------------------------------------------------
# Food, drink, money: block a BARE taking phrase only
# ---------------------------------------------------------------------------
BARE_TAKING = ["le li", "maine li", "maine liya", "ले ली", "मैंने ली", "took it", "I took it", "le chuka"]


@pytest.mark.parametrize("entry", lexicon.OTHER_ACTIVITY_WORDS)
def test_a_food_or_money_word_next_to_a_bare_taking_phrase_is_not_taken(entry):
    for taken in BARE_TAKING:
        for text in (f"{entry} {taken}", f"{taken} {entry}", f"maine {entry} {taken}", f"{entry} ke saath {taken}"):
            assert classify(text, BP).label != "reported_taken", ascii(text)
            assert rule(text, BP) in ("R7_other_time_or_dose", "R6_negation_other", "R3_conflict", "R4_not_taken", "R2_question", "R1_help"), ascii(text)


@pytest.mark.parametrize("entry", lexicon.OTHER_ACTIVITY_WORDS)
def test_a_food_or_money_word_does_not_stop_a_statement_that_names_the_medicine(entry):
    # "khane ke baad goli le li": the medicine word in the same statement says what was taken
    for medicine in ("goli", "dawai", "tablet", "गोली"):
        text = f"{entry} {medicine} le li"
        assert rule(text, BP) == "R8_taken", ascii(text)
        text = f"{medicine} {entry} ke saath le li"
        assert rule(text, BP) == "R8_taken", ascii(text)


@pytest.mark.parametrize("entry", lexicon.OTHER_ACTIVITY_WORDS)
def test_a_food_statement_without_a_taking_phrase_does_not_stop_another_statement(entry):
    assert rule(f"{entry}, dawai le li", BP) == "R8_taken"
    assert rule(f"{entry} aur dawai le li", BP) == "R8_taken"
    assert rule(entry, BP) == "R10_no_match"


# ---------------------------------------------------------------------------
# Another medicine: the qualifiers
# ---------------------------------------------------------------------------
WALI_FAMILY = ("wali", "wala", "wale", "vali", "vala", "vale", "वाली", "वाला", "वाले")
EVERYDAY_QUALIFIERS = ("ki", "ka", "ke", "ke liye", "की", "का", "के", "के लिए")


def test_the_qualifier_list_is_the_wali_family_plus_the_four_everyday_words():
    assert set(lexicon.QUALIFIERS) == set(WALI_FAMILY) | set(EVERYDAY_QUALIFIERS)


@pytest.mark.parametrize("qualifier", WALI_FAMILY)
def test_the_wali_family_names_a_medicine_and_another_name_is_not_taken(qualifier):
    latin = not is_devanagari(qualifier)
    own, other = ("BP", "sugar") if latin else ("बीपी", "शुगर")
    reminder = BP if latin else BP_DEVANAGARI
    taking = "le li" if latin else "ले ली"
    assert rule(f"{own} {qualifier} {taking}", reminder) == "R8_taken"
    assert rule(f"{other} {qualifier} {taking}", reminder) == "R7_other_time_or_dose"
    assert rule(f"{other} {qualifier} {taking}") == "R7_other_time_or_dose"  # no reminder: cannot be confirmed
    assert rule(f"{qualifier} {taking}", reminder) == "R7_other_time_or_dose"  # which one? nothing before it


@pytest.mark.parametrize("qualifier", EVERYDAY_QUALIFIERS)
@pytest.mark.parametrize("medicine", ["goli", "dawai", "dawa", "tablet", "गोली", "दवा", "टेबलेट"])
def test_ki_ka_ke_name_a_medicine_only_when_a_medicine_word_follows(qualifier, medicine):
    latin = not is_devanagari(qualifier)
    own, other = ("BP", "sugar") if latin else ("बीपी", "शुगर")
    reminder = BP if latin else BP_DEVANAGARI
    taking = "le li" if latin else "ले ली"
    # a medicine word follows: the word before is the medicine's name
    assert rule(f"{own} {qualifier} {medicine} {taking}", reminder) == "R8_taken"
    assert rule(f"{other} {qualifier} {medicine} {taking}", reminder) == "R7_other_time_or_dose"
    # something else follows ("ke baad"): an everyday word, not a medicine name
    assert rule(f"{other} {qualifier} baad {taking}", reminder) == "R8_taken"


# ---------------------------------------------------------------------------
# An independent oracle checks 30,000 random replies
# ---------------------------------------------------------------------------
def pool_of(*names):
    entries = []
    for name in names:
        entries.extend(getattr(lexicon, name))
    return entries


NEUTRAL_WORDS = ["mausam", "aaj", "ghar", "bahut", "accha", "hmm", "ok", "theek", "thank you", "बहुत", "घर", "आज", "तो", "maine", "main", "mujhe", "dawai"]
QUALIFIER_FREE_POOLS = {
    "taken": pool_of("TAKEN_PHRASES"),
    "yes": pool_of("AFFIRMATIVE_WORDS"),
    "filler": pool_of("NO_FILLERS"),
    "neutral": NEUTRAL_WORDS,
    "medicine": pool_of("MEDICINE_WORDS"),
    "negation": pool_of("NEGATIONS"),
    "question": pool_of("QUESTION_PHRASES"),
    "help": pool_of("HELP_PHRASES"),
    "forgot": pool_of("FORGOT_PHRASES"),
    "missed": pool_of("MISSED_PHRASES"),
    "other_time": pool_of("OTHER_TIME_WORDS"),
    "future": pool_of("FUTURE_PHRASES"),
    "extra": pool_of("EXTRA_DOSE_WORDS"),
    "unsure": pool_of("UNSURE_WORDS"),
    "descriptor": pool_of("DESCRIPTOR_WORDS"),
    "activity": pool_of("OTHER_ACTIVITY_WORDS"),
    "repeat": pool_of("REPEAT_PHRASES"),
    "conjunction": pool_of("CONJUNCTIONS"),
}
CLEAN_KINDS = ["taken"] * 6 + ["yes"] * 2 + ["filler"] + ["neutral"] * 2 + ["medicine"]
ALL_KINDS = list(QUALIFIER_FREE_POOLS)
SEPARATORS = [" ", " ", " ", " ", ", ", " aur ", ". ", "? ", " par ", "; ", " ... ", " | "]


def random_reply(rng):
    kinds = CLEAN_KINDS if rng.random() < 0.5 else ALL_KINDS + CLEAN_KINDS
    parts = []
    for _ in range(rng.randint(1, 6)):
        parts.append(rng.choice(QUALIFIER_FREE_POOLS[rng.choice(kinds)]))
        parts.append(rng.choice(SEPARATORS))
    return "".join(parts).strip()


def reasons_it_cannot_be_taken(text):
    """Everything in the reply that must stop 'reported_taken', found WITHOUT the classifier's rules."""
    prepared = prepare(text)
    reasons = []
    if prepared.has_question_mark:
        reasons.append("question mark")
    for name in ("help", "question", "unsure", "extra_dose", "negations", "forgot", "missed", "future", "other_time", "descriptors", "repeat"):
        if LX.find(name, prepared):
            reasons.append(name)
    if not LX.find("taken", prepared):
        reasons.append("no taking phrase")
    for clause in prepared.clauses:
        if (
            LX.other_activity.found_in(clause)
            and LX.taken.found_in(clause)
            and not LX.medicine_words.found_in(clause)
        ):
            reasons.append("food or money next to a bare taking phrase")
    return reasons


def test_the_random_replies_are_varied_enough_to_mean_something():
    rng = random.Random(20261124)
    labels = {}
    for _ in range(3000):
        label = classify(random_reply(rng), BP).label
        labels[label] = labels.get(label, 0) + 1
    assert set(labels) == set(RULE_LABELS.values())
    assert all(count >= 30 for count in labels.values()), labels


def test_reported_taken_is_impossible_for_30000_random_replies_with_a_blocker():
    rng = random.Random(20261124)
    taken_count = 0
    violations = []
    for _ in range(30000):
        text = random_reply(rng)
        result = classify(text, BP)
        if result.label == "reported_taken":
            taken_count += 1
            reasons = reasons_it_cannot_be_taken(text)
            if reasons:
                violations.append((text, reasons))
    assert taken_count > 1500, taken_count  # the property is not empty
    assert not violations, [(ascii(text), reasons) for text, reasons in violations[:5]]


def test_the_other_labels_also_need_their_words_for_30000_random_replies():
    rng = random.Random(7)
    for _ in range(30000):
        text = random_reply(rng)
        prepared = prepare(text)
        result = classify(text, BP)
        help_found = bool(LX.find("help", prepared))
        question = prepared.has_question_mark or bool(LX.find("question", prepared))
        # help is decided first, and only by a help word
        assert (result.rule_id == "R1_help") == help_found, ascii(text)
        # a question is decided second, and only by a question marker (when there is no help word)
        if not help_found:
            assert (result.rule_id == "R2_question") == question, ascii(text)
        if result.label == "repeat_request":
            assert LX.find("repeat", prepared), ascii(text)
        if result.label == "reported_not_taken":
            for name in ("unsure", "extra_dose", "repeat", "help", "question"):
                assert not LX.find(name, prepared), (name, ascii(text))
            assert LX.find("negations", prepared) or LX.find("forgot", prepared) or LX.find("missed", prepared), ascii(text)
        if result.rule_id == "R9_ambiguous_yes":
            assert LX.find("affirmative", prepared), ascii(text)
            assert not LX.find("taken", prepared), ascii(text)


# ---------------------------------------------------------------------------
# 3. NO GUESSING: a spelling that is not listed is never "taken"
# ---------------------------------------------------------------------------
def test_deleting_one_letter_of_a_taking_phrase_never_gives_taken_unless_another_phrase_is_found():
    checked = 0
    for entry in lexicon.TAKEN_PHRASES:
        for position in range(len(entry)):
            typed = entry[:position] + entry[position + 1 :]
            if not typed.strip():
                continue
            checked += 1
            if not found("taken", typed):
                assert classify(typed).label != "reported_taken", (ascii(entry), ascii(typed))
    assert checked > 5000


def test_swapping_two_letters_of_a_taking_phrase_never_gives_taken_unless_a_phrase_is_found():
    for entry in lexicon.TAKEN_PHRASES[:300]:
        for position in range(len(entry) - 1):
            typed = entry[:position] + entry[position + 1] + entry[position] + entry[position + 2 :]
            if not found("taken", typed):
                assert classify(typed).label != "reported_taken", (ascii(entry), ascii(typed))


# ---------------------------------------------------------------------------
# 2. COVERAGE: every approved entry is used in a sentence the classifier answers as expected
# ---------------------------------------------------------------------------
# For each list: (sentence with {} for the entry, the rule that must decide, a CONTRAST sentence or None).
# The contrast is the same sentence with the entry replaced by a neutral word (or with a changed word).
# It must be decided by a DIFFERENT rule: that is what shows the entry matters.
# Latin entries use the first set, Devanagari entries the second. "BP wali dawa" is the reminder.
NEUTRAL = {"lat": "mausam", "dev": "मौसम"}
FRAMES = {
    "help": {"lat": ("{}", "R1_help", None), "dev": ("{}", "R1_help", None)},
    "question": {"lat": ("{}", "R2_question", None), "dev": ("{}", "R2_question", None)},
    "conjunctions": {
        "lat": ("haan {} nahi", "R3_conflict", "haan mausam nahi"),
        "dev": ("हां {} नहीं", "R3_conflict", "हां मौसम नहीं"),
    },
    "negations": {
        "lat": ("maine goli {} li", "R4_not_taken", "maine goli li"),
        "dev": ("मैंने गोली {} ली", "R4_not_taken", "मैंने गोली ली"),
    },
    "taken": {"lat": ("{}", "R8_taken", None), "dev": ("{}", "R8_taken", None)},
    "take_verbs": {
        "lat": ("maine goli nahi {}", "R4_not_taken", "maine goli nahi"),
        "dev": ("मैंने गोली नहीं {}", "R4_not_taken", "मैंने गोली नहीं"),
    },
    "forgot": {"lat": ("{}", "R4_not_taken", "{} li"), "dev": ("{}", "R4_not_taken", "{} ली")},
    "no_fillers": {"lat": ("{} nahi", "R4_not_taken", "mausam nahi"), "dev": ("{} नहीं", "R4_not_taken", "मौसम नहीं")},
    "repeat": {"lat": ("{}", "R5_repeat", None), "dev": ("{}", "R5_repeat", None)},
    "affirmative": {"lat": ("{}", "R9_ambiguous_yes", "{} mausam"), "dev": ("{}", "R9_ambiguous_yes", "{} मौसम")},
    "other_time": {
        "lat": ("{} maine dawai le li", "R7_other_time_or_dose", "mausam maine dawai le li"),
        "dev": ("{} मैंने दवा ले ली", "R7_other_time_or_dose", "मौसम मैंने दवा ले ली"),
    },
    "future": {
        "lat": ("{} maine dawai le li", "R7_other_time_or_dose", "mausam maine dawai le li"),
        "dev": ("{} मैंने दवा ले ली", "R7_other_time_or_dose", "मौसम मैंने दवा ले ली"),
    },
    "extra_dose": {
        "lat": ("{} maine dawai le li", "R7_other_time_or_dose", "mausam maine dawai le li"),
        "dev": ("{} मैंने दवा ले ली", "R7_other_time_or_dose", "मौसम मैंने दवा ले ली"),
    },
    "qualifiers": {
        "lat": ("sugar {} dawai le li", "R7_other_time_or_dose", "BP {} dawai le li"),
        "dev": ("शुगर {} दवा ले ली", "R7_other_time_or_dose", "बीपी {} दवा ले ली"),
    },
    "other_activity": {
        "lat": ("{} le li", "R7_other_time_or_dose", "{} goli le li"),
        "dev": ("{} ले ली", "R7_other_time_or_dose", "{} गोली ले ली"),
    },
    "unsure": {
        "lat": ("{} maine dawai le li", "R7_other_time_or_dose", "mausam maine dawai le li"),
        "dev": ("{} मैंने दवा ले ली", "R7_other_time_or_dose", "मौसम मैंने दवा ले ली"),
    },
    "missed": {"lat": ("dawai {}", "R4_not_taken", "{}"), "dev": ("दवा {}", "R4_not_taken", "{}")},
    "descriptors": {
        "lat": ("{} goli le li", "R7_other_time_or_dose", "mausam goli le li"),
        "dev": ("{} गोली ले ली", "R7_other_time_or_dose", "मौसम गोली ले ली"),
    },
    "medicine_words": {
        "lat": ("khane ke baad {} le li", "R8_taken", "khane ke baad mausam le li"),
        "dev": ("खाने के बाद {} ले ली", "R8_taken", "खाने के बाद मौसम ले ली"),
    },
}


def frame_for(list_name, entry):
    script = "dev" if is_devanagari(entry) else "lat"
    main, expected, contrast = FRAMES[list_name][script]
    return script, main.format(entry), expected, (contrast.format(entry) if contrast else None)


def expected_after_the_top_of_the_ladder(sentence, frame_rule):
    # help (R1) and a question (R2) decide before everything else; a few entries are also such words
    prepared = prepare(sentence)
    if LX.find("help", prepared):
        return "R1_help"
    if prepared.has_question_mark or LX.find("question", prepared):
        return "R2_question"
    return frame_rule


def reminder_for(script):
    return BP_DEVANAGARI if script == "dev" else BP


def all_entries():
    for list_name, entries in lexicon.CATEGORIES.items():
        for entry in entries:
            yield list_name, entry


def test_every_list_of_the_lexicon_has_a_frame():
    assert set(FRAMES) == set(lexicon.CATEGORIES)


def test_every_approved_entry_is_used_in_a_sentence_that_the_classifier_answers_as_expected():
    covered = {name: set() for name in lexicon.CATEGORIES}
    problems = []
    rules_seen = set()
    for list_name, entry in all_entries():
        script, sentence, frame_rule, contrast = frame_for(list_name, entry)
        reminder = reminder_for(script)
        prepared = prepare(sentence)
        tokens = phrase_tokens(entry)
        # the sentence really contains the entry (a joining word is cut out of every clause)
        if list_name == "conjunctions":
            contains = len(prepared.clauses) == 2 and tokens[0] not in {w for c in prepared.clauses for w in c}
        else:
            contains = tokens in LX.find(list_name, prepared)
        if not contains:
            problems.append((list_name, ascii(entry), ascii(sentence), "entry not found in its sentence"))
            continue
        expected = expected_after_the_top_of_the_ladder(sentence, frame_rule)
        got = classify(sentence, reminder).rule_id
        rules_seen.add(got)
        if got != expected:
            problems.append((list_name, ascii(entry), ascii(sentence), got, expected))
            continue
        if contrast is not None and expected == frame_rule:
            contrast_rule = classify(contrast, reminder).rule_id
            if contrast_rule == got:
                problems.append((list_name, ascii(entry), ascii(contrast), "the contrast sentence gives the same rule", got))
                continue
        covered[list_name].add(tokens)
    assert not problems, f"{len(problems)} problems, for example {problems[:5]}"
    for list_name in lexicon.CATEGORIES:
        assert covered[list_name] == set(getattr(LX, list_name).phrases), list_name
    # Every rule that is driven by a lexicon entry is reached by some entry. R10 (nothing matched) is by
    # definition reached by no entry, and R6 needs a negation next to something that is not a plain
    # "not taken"; both are tested sentence by sentence in tests/test_intent.py.
    assert rules_seen == set(RULE_IDS) - {"R6_negation_other", "R10_no_match"}


def test_the_number_of_entries_exercised_is_the_number_in_the_lexicon():
    total = sum(len(entries) for entries in lexicon.CATEGORIES.values())
    exercised = sum(1 for _ in all_entries())
    assert exercised == total
    # the approved lexicon has 3,062 entries (Stage 1c); a lexicon that lost most of them must fail loudly
    assert total >= 3000


# Spellings that lexicon.py says are "also approved, but not written out": after cleaning they are the
# same words as an entry (a doubled letter, or another spelling of nahi). Each one is typed here.
ALSO_APPROVED = [
    # (list, typed form, sentence frame with {}, expected rule)
    ("negations", "nahin", "maine goli {} li", "R4_not_taken"),
    ("negations", "nahee", "maine goli {} li", "R4_not_taken"),
    ("negations", "nhi", "maine goli {} li", "R4_not_taken"),
    ("negations", "नही", "मैंने गोली {} ली", "R4_not_taken"),
    ("negations", "नहिं", "मैंने गोली {} ली", "R4_not_taken"),
    ("negations", "नहि", "मैंने गोली {} ली", "R4_not_taken"),
    ("question", "ya nahin", "{}", "R2_question"),
    ("question", "ya nhi", "{}", "R2_question"),
    ("question", "या नही", "{}", "R2_question"),
    ("help", "sans", "{}", "R1_help"),
    ("help", "११२", "{}", "R1_help"),
    ("help", "१०८", "{}", "R1_help"),
    ("repeat", "samajh nahin aaya", "{}", "R5_repeat"),
    ("repeat", "samajh nhi aaya", "{}", "R5_repeat"),
    ("repeat", "samjh nhi aaya", "{}", "R5_repeat"),
    ("repeat", "samaj nhi aaya", "{}", "R5_repeat"),
    ("repeat", "समझ नही आया", "{}", "R5_repeat"),
    ("repeat", "समझ नही आई", "{}", "R5_repeat"),
    ("repeat", "सुनाई नही दिया", "{}", "R5_repeat"),
    ("repeat", "आवाज नही आ रही", "{}", "R5_repeat"),
    ("affirmative", "han", "{}", "R9_ambiguous_yes"),
    ("affirmative", "hanji", "{}", "R9_ambiguous_yes"),
    ("future", "bad mein", "{} maine dawai le li", "R7_other_time_or_dose"),
    ("future", "bad me", "{} maine dawai le li", "R7_other_time_or_dose"),
    ("extra_dose", "adhi", "{} goli le li", "R7_other_time_or_dose"),
    ("extra_dose", "adha", "{} goli le li", "R7_other_time_or_dose"),
    ("extra_dose", "bar bar", "{} maine dawai le li", "R7_other_time_or_dose"),
    ("extra_dose", "do bar", "{} maine dawai le li", "R7_other_time_or_dose"),
    ("extra_dose", "2 bar", "{} maine dawai le li", "R7_other_time_or_dose"),
    ("other_activity", "daal", "{} le li", "R7_other_time_or_dose"),
]


@pytest.mark.parametrize("list_name,typed,frame,expected", ALSO_APPROVED, ids=[f"{row[0]}:{row[1]}" for row in ALSO_APPROVED])
def test_the_spellings_that_are_approved_but_not_written_out_are_found_and_decide_as_expected(list_name, typed, frame, expected):
    sentence = frame.format(typed)
    assert phrase_tokens(typed) in LX.find(list_name, prepare(sentence))
    assert rule(sentence, BP) == expected, ascii(sentence)


def test_the_products_that_lexicon_py_lists_as_produced_by_the_building_blocks_are_all_exercised():
    products = [
        "do goli", "do goliyan", "do tablet", "do tablets", "do dawai", "do capsule", "teen goli", "teen tablet", "dono goli", "dono goliyan",
        "dono dawai", "dono tablet", "two tablets", "two tablet", "two pills", "two pill", "three tablets", "three pills", "2 goli", "2 tablet",
        "2 tablets", "2 pills", "दो गोली", "दो गोलियां", "दो टेबलेट", "दो टैबलेट", "दो दवाई", "तीन गोली", "तीन गोलियां", "दोनों गोली",
        "दोनों गोलियां", "दोनों दवाई",
    ]
    for product in products:
        assert phrase_tokens(product) in LX.extra_dose.phrases, product
        sentence = f"{product} le li" if not is_devanagari(product) else f"{product} ले ली"
        assert rule(sentence, BP) == "R7_other_time_or_dose", ascii(sentence)
        assert classify(sentence, BP).label == "unclear"


# ---------------------------------------------------------------------------
# Every approved list entry that is a whole answer gives the answer of its list
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("entry", lexicon.HELP_PHRASES)
def test_every_help_phrase_alone_is_a_help_request(entry):
    assert rule(entry) == "R1_help", ascii(entry)


@pytest.mark.parametrize("entry", lexicon.HELP_PHRASES[::4])
def test_every_help_phrase_beats_a_taking_phrase_a_not_taken_and_a_question(entry):
    for text in (f"le li {entry}", f"{entry} le li", f"{entry}, nahi li", f"{entry} kya", f"nahi {entry}", f"{entry}, haan"):
        assert rule(text) == "R1_help", ascii(text)


@pytest.mark.parametrize("entry", lexicon.QUESTION_PHRASES)
def test_every_question_phrase_gives_a_question_unless_it_is_also_a_help_word(entry):
    assert rule(entry) == ("R1_help" if found("help", entry) else "R2_question"), ascii(entry)
    for text in (f"le li {entry}", f"{entry} le li", f"{entry}, nahi li"):
        assert rule(text) in ("R1_help", "R2_question"), ascii(text)


@pytest.mark.parametrize("entry", lexicon.REPEAT_PHRASES)
def test_every_repeat_phrase_is_a_repeat_request_and_never_a_not_taken(entry):
    result = classify(entry)
    assert (result.label, result.rule_id) == ("repeat_request", "R5_repeat"), ascii(entry)


@pytest.mark.parametrize("entry", lexicon.AFFIRMATIVE_WORDS)
def test_every_yes_word_alone_is_unclear_never_taken(entry):
    result = classify(entry)
    assert (result.label, result.rule_id) == ("unclear", "R9_ambiguous_yes"), ascii(entry)


@pytest.mark.parametrize("entry", lexicon.FORGOT_PHRASES)
def test_every_forgot_phrase_alone_is_a_not_taken(entry):
    result = classify(entry)
    assert (result.label, result.rule_id) == ("reported_not_taken", "R4_not_taken"), ascii(entry)


@pytest.mark.parametrize("entry", lexicon.TAKEN_PHRASES)
def test_every_taking_phrase_alone_is_reported_taken(entry):
    result = classify(entry)
    assert (result.label, result.rule_id) == ("reported_taken", "R8_taken"), ascii(entry)


@pytest.mark.parametrize("entry", lexicon.TAKEN_PHRASES[::7])
def test_every_taking_phrase_is_stopped_by_a_negation_a_question_and_a_day(entry):
    for text in (f"nahi {entry}", f"{entry}, nahi li", f"{entry} kya", f"kal {entry}", f"{entry} kal", f"shayad {entry}", f"{entry} lunga"):
        assert classify(text).label != "reported_taken", ascii(text)


def test_the_four_labels_of_the_lists_that_are_decided_alone_are_the_only_ones_a_single_word_can_give():
    # one entry of every list typed alone: which labels appear, and that none of the blocking lists gives "taken"
    seen = {}
    for list_name, entries in lexicon.CATEGORIES.items():
        if list_name == "conjunctions":
            continue
        labels = {classify(entry).label for entry in entries}
        seen[list_name] = labels
    for blocking in ("help", "question", "negations", "forgot", "missed", "other_time", "future", "unsure", "descriptors", "extra_dose", "other_activity"):
        assert "reported_taken" not in seen[blocking], blocking
    assert seen["taken"] == {"reported_taken"}
    assert seen["affirmative"] == {"unclear"}
    assert seen["repeat"] == {"repeat_request"}
    assert seen["help"] == {"help_requested"}
