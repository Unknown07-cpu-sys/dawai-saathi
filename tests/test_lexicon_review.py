"""Milestone 4, Stage 1b: the reviewed Hindi word lists (reviewer's sheet of 19 Nov 2026).

These tests need no database and no web server. They prove, one by one, that the changes in the
reviewed sheet (M4_PHRASE_REVIEW_approved.md) are in app/services/lexicon.py, that the cleaning in
app/services/intent.py supports them, and that the safe-direction rules still hold.

IMPORTANT: Stage 1 only CLEANS, SPLITS and MATCHES words. It does not decide what a reply means.
A test here says "this word or phrase is found"; it never says "this reply is taken". The final
rules (Stage 2) are not written yet.

Devanagari is written out as real text in this file (UTF-8). Characters that are easy to lose or to
mistype (the nukta, the two nasal signs, invisible characters) are written with chr().
"""

import itertools
import time

import pytest

from app.services import intent, lexicon
from app.services.intent import get_lexicon, phrase_tokens, prepare

LX = get_lexicon()
NAMES = list(lexicon.CATEGORIES)
CANDRABINDU = chr(0x0901)
ANUSVARA = chr(0x0902)
NUKTA = chr(0x093C)


def found(name, text):
    """The phrases of list `name` that Stage 1 finds in the typed reply `text`."""
    return get_lexicon().find(name, prepare(text))


def has(name, text):
    return bool(found(name, text))


# Written out literally in lexicon.py: the entries of the first draft that the reviewer KEPT, plus the approved
# additions. Generated from the reviewed sheet; a test proves each one is a listed phrase of that list.
LITERAL_ENTRIES = {
    "conjunctions": (
        "aur", "par", "lekin", "magar", "parantu", "kintu", "ya", "but", "and", "or", "however",
        "और", "पर", "लेकिन", "मगर", "परंतु", "परन्तु", "किंतु", "किन्तु", "या", "pr", "lekn",
        "kyunki", "kyuki", "kyonki", "isliye", "jabki", "halanki", "balki", "warna", "क्योंकि",
        "इसलिए", "जबकि", "हालांकि", "बल्कि", "वरना",
    ),
    "negations": (
        "nahi", "no", "not", "never", "nope", "nah", "didnt", "havent", "hasnt", "dont", "doesnt",
        "wasnt", "wont", "cant", "cannot", "नहीं", "isnt", "arent", "hadnt", "wouldnt", "couldnt",
        "shouldnt", "neither", "nor", "none", "nothing", "without", "bina", "बिना",
    ),
    "question": (
        "kya", "क्या", "did i", "have i", "do i", "am i", "was i", "can i", "should i", "kaun",
        "kaunsi", "kaunsa", "kab", "kyun", "kyon", "kyu", "kaise", "kahan", "kitni", "kitne",
        "kisne", "ya nahi", "what", "when", "why", "who", "which", "कौन", "कौनसी", "कौनसा",
        "कौन सी", "कौन सा", "कब", "क्यों", "क्यूं", "कैसे", "कहां", "कितनी", "कितने", "किसने",
        "या नहीं",
    ),
    "help": (
        "bachao", "bachaiye", "madad", "madat", "sahayata", "chakkar", "dard", "bukhar", "ulti",
        "ghabrahat", "ghabra", "behosh", "bimar", "kamzori", "saans", "dhadkan", "seene", "seena",
        "tabiyat", "tabiat", "tabyat", "gir gaya", "gir gayi", "gir gai", "girgaya", "girgayi",
        "doctor bulao", "doctor ko bulao", "doctor chahiye", "hospital chalo", "hospital le chalo",
        "theek nahi", "thik nahi", "112", "108", "help", "sos", "emergency", "ambulance", "unwell",
        "sick", "dizzy", "dizziness", "faint", "fainting", "fainted", "vomit", "vomiting",
        "nausea", "nauseous", "fever", "breathless", "breathe", "breathing", "bleeding", "fallen",
        "fell down", "pain", "uneasy", "weakness", "feel weak", "feeling weak", "not well",
        "not feeling well", "dont feel well", "not feel well", "feeling bad", "feel bad",
        "heart attack", "बचाओ", "बचाइए", "मदद", "सहायता", "हेल्प", "इमरजेंसी", "एमरजेंसी",
        "एम्बुलेंस", "एंबुलेंस", "चक्कर", "दर्द", "बुखार", "उल्टी", "घबराहट", "घबरा", "बेहोश",
        "बीमार", "कमजोरी", "सांस", "धड़कन", "सीने", "सीना", "तबीयत", "तबियत", "गिर गया", "गिर गई",
        "गिर गयी", "डॉक्टर बुलाओ", "डॉक्टर को बुलाओ", "डॉक्टर चाहिए", "हॉस्पिटल चलो", "ठीक नहीं",
        "takleef", "taklif", "bechaini", "bechain", "behoshi", "beemar", "ghabrata", "ghabrati",
        "michla", "michlana", "jee michla", "dam ghut", "dum ghut", "thanda pasina", "sir ghoom",
        "sar ghoom", "sir ghum", "sar ghum", "andhera chha", "aankhon ke aage andhera",
        "kamzor lag raha", "kamzor lag rahi", "kamjori", "gir pada", "gir padi", "gir gaye",
        "main gira", "main giri", "fisal gaya", "fisal gayi", "phisal gaya", "phisal gayi",
        "slip ho gaya", "slip gaya", "slip gayi", "slipped", "chot", "chot lagi", "khoon", "khun",
        "lakwa", "jaldi aao", "jaldi bulao", "aspatal chalo", "aspatal le chalo", "doctor bulaiye",
        "doctor ko bulaiye", "doctor ko phone", "im ill", "i am ill", "feel ill", "feeling ill",
        "fell off", "fell over", "fell from", "fell in", "तकलीफ", "बेचैनी", "बेहोशी", "घबराता",
        "घबराती", "मिचला", "मिचलाना", "जी मिचला", "दम घुट", "ठंडा पसीना", "सिर घूम", "सर घूम",
        "अंधेरा छा", "कमजोर लग", "गिर पड़ा", "गिर पड़ी", "गिर गए", "गिर गये", "फिसल गया",
        "फिसल गई", "फिसल गयी", "चोट", "चोट लगी", "खून", "लकवा", "सुन्न", "जल्दी आओ", "जल्दी बुलाओ",
        "अस्पताल चलो", "अस्पताल ले चलो", "हॉस्पिटल ले चलो", "डॉक्टर बुलाइए", "डॉक्टर को बुलाइए",
        "डॉक्टर को फोन", "फीवर", "चेस्ट पेन", "हार्ट अटैक", "ब्रीदिंग", "वोमिट", "वोमिटिंग",
        "saas phool", "saas nahi aa", "सास फूल", "सास नहीं आ", "बिमार", "mar jaunga", "mar jaungi",
        "mar raha", "mar rahi", "marna chahta", "marna chahti", "jeena nahi", "मर जाऊंगा",
        "मर जाऊंगी", "मर रहा", "मर रही", "मरना चाहता", "मरना चाहती", "जीना नहीं",
    ),
    "taken": (
        "le li", "leli", "le liya", "le lia", "leliya", "lelia", "maine li", "maine liya",
        "maine lia", "took it", "took medicine", "took medicines", "took tablet", "took pill",
        "took pills", "took the medicine", "took the tablet", "took the pill", "took the pills",
        "have taken", "ive taken", "taken it", "already taken", "already took", "ले ली", "लेली",
        "ले लिया", "लेलिया", "मैंने ली", "मैंने लिया", "mene li", "mene liya", "mene lia",
        "main ne li", "main ne liya", "le chuka", "le chuki", "le chuke", "मैने ली", "मैने लिया",
        "ले चुका", "ले चुकी", "ले चुके",
    ),
    "take_verbs": (
        "li", "liya", "lia", "le", "lena", "leni", "lene", "take", "took", "taken", "taking",
        "takes", "ली", "लिया", "ले", "लेना", "लेनी", "लेने",
    ),
    "forgot": (
        "bhool gaya", "bhool gayi", "bhool gai", "bhul gaya", "bhul gayi", "bhul gai", "bhoolgaya",
        "bhoolgayi", "bhulgaya", "bhulgayi", "forgot", "भूल गया", "भूल गई", "भूल गयी", "भुल गया",
        "भुल गई", "भुल गयी", "bhool gaye", "bhul gaye", "bhoolgaye", "bhulgaye", "forgotten",
        "forget", "भूल गए", "भूल गये", "भुल गए", "भुल गये",
    ),
    "no_fillers": (
        "ji", "jee", "abhi", "tak", "bilkul", "to", "toh", "yet", "please", "जी", "अभी", "तक",
        "बिल्कुल", "बिलकुल", "तो", "maine", "mene", "मैंने", "मैने",
    ),
    "repeat": (
        "samajh nahi aaya", "samajh mein nahi aaya", "samajh nahi aayi", "samjh nahi aaya",
        "samjha nahi", "sunai nahi diya", "sunayi nahi diya", "sunai nahi de raha",
        "awaz nahi aa rahi", "repeat", "say again", "once more", "pardon", "समझ नहीं आया",
        "समझ में नहीं आया", "समझ नहीं आई", "समझा नहीं", "सुनाई नहीं दिया", "आवाज नहीं आ रही",
        "रिपीट", "samaj nahi aaya", "samajh me nahi aaya", "samajh main nahi aaya",
        "समझ मे नही आया", "sunai nahi de rahi", "sunayi nahi de rahi", "सुनाई नहीं दे रहा",
        "सुनाई नहीं दे रही", "zor se bolo", "zor se boliye", "dheere bolo", "dheere boliye",
        "speak louder", "speak slowly", "louder", "slowly", "come again", "say that again",
        "जोर से बोलो", "जोर से बोलिए", "धीरे बोलो", "धीरे बोलिए",
    ),
    "affirmative": (
        "haan", "ha", "haanji", "ji", "jee", "yes", "yeah", "yep", "yup", "yea", "ok", "okay",
        "theek", "thik", "hai", "hain", "accha", "achcha", "sahi", "sure", "bilkul", "alright",
        "हां", "हा", "हांजी", "जी", "ठीक", "है", "हैं", "अच्छा", "सही", "ओके", "यस", "बिल्कुल",
        "बिलकुल", "श्योर", "येस",
    ),
    "other_time": (
        "kal", "parso", "parson", "subah", "subha", "dopahar", "dopehar", "dophar", "shaam",
        "raat", "yesterday", "tomorrow", "morning", "afternoon", "evening", "tonight", "night",
        "noon", "कल", "परसों", "सुबह", "दोपहर", "शाम", "रात", "dupahar", "dupehar", "pichhle",
        "pichle", "pichhli", "pichli", "savere", "sawere", "पिछले", "पिछली", "सवेरे",
    ),
    "future": (
        "lunga", "lungi", "loonga", "loongi", "lenge", "lete", "leta", "leti", "lena hai",
        "leni hai", "khaunga", "khaungi", "baad mein", "baadmein", "thodi der", "later",
        "will take", "ill take", "going to take", "about to take", "लूंगा", "लूंगी", "लेंगे",
        "लेता", "लेती", "लेना है", "लेनी है", "खाऊंगा", "खाऊंगी", "बाद में", "थोड़ी देर", "lega",
        "legi", "khaonga", "khaongi", "baad me", "baadme", "lena chahiye", "leni chahiye", "roz",
        "rozana", "har roz", "daily", "every day", "everyday", "gonna take", "shall take",
        "will be taking", "will have", "लुंगा", "लुंगी", "लेगा", "लेगी", "बाद मे", "लेना चाहिए",
        "लेनी चाहिए", "रोज", "रोजाना", "हर रोज",
    ),
    "extra_dose": (
        "dobara", "dubara", "phir", "fir", "again", "twice", "double", "extra", "zyada", "jyada",
        "doosri", "dusri", "doosra", "dusra", "do baar", "दोबारा", "दुबारा", "फिर", "ज्यादा",
        "दूसरी", "दूसरा", "दो बार", "डबल", "एक्स्ट्रा", "two capsules", "aadhi", "aadha", "half",
        "thodi", "thoda", "ek aur", "aur ek", "aur le", "aur li", "आधी", "आधा", "थोड़ा", "थोड़ी",
        "baar baar", "kai baar", "teen baar", "dobar", "2 baar", "do dafa", "do dafe", "zada",
        "jada", "adhik", "dugna", "duguna", "dugni", "duguni", "doguna", "doguni", "teesri",
        "teesra", "doosre", "dusre", "दो दफा", "तीन बार", "बार बार", "जादा", "अधिक", "दुगना",
        "दुगनी", "दुगुना", "दुगुनी", "दोगुना", "दोगुनी", "तीसरी", "तीसरा", "दूसरे", "nai", "nayi",
        "naya", "नई", "नयी", "नया",
    ),
    "qualifiers": (
        "wali", "wala", "wale", "vali", "vala", "vale", "वाली", "वाला", "वाले", "ki", "ka", "ke",
        "ke liye", "की", "का", "के", "के लिए",
    ),
    "other_activity": (
        "khana", "khane", "roti", "chawal", "nashta", "nasta", "chai", "chay", "paani", "doodh",
        "dudh", "bhojan", "lunch", "dinner", "breakfast", "tea", "coffee", "water", "food", "meal",
        "milk", "ate", "eat", "eating", "drink", "drank", "खाना", "खाने", "रोटी", "चावल", "नाश्ता",
        "चाय", "पानी", "दूध", "भोजन", "sabzi", "sabji", "dal", "dahi", "phal", "fal", "biscuit",
        "bread", "juice", "lassi", "paratha", "khichdi", "daliya", "paan", "bhaat", "rice",
        "fruit", "egg", "snack", "snacks", "सब्जी", "दाल", "दही", "फल", "बिस्कुट", "ब्रेड", "जूस",
        "लस्सी", "पराठा", "खिचड़ी", "दलिया", "पान", "भात", "kharid", "kharida", "kharidi",
        "khareed", "chhutti", "chutti", "salah", "bought", "खरीद", "खरीदी", "खरीदा", "छुट्टी",
        "सलाह",
    ),
    "unsure": (
        "shayad", "lagta", "lagti", "yaad", "pata", "malum", "maloom", "maybe", "perhaps",
        "probably", "think", "guess", "शायद", "लगता", "लगती", "याद", "पता", "मालूम",
    ),
    "missed": (
        "chhoot gaya", "chhoot gayi", "chhoot gai", "chhoot gaye", "chhut gaya", "chhut gayi",
        "chhut gai", "chhut gaye", "miss ho gaya", "miss ho gayi", "miss ho gai", "missed",
        "skipped", "छूट गया", "छूट गई", "छूट गयी", "छूट गए", "मिस हो गया", "मिस हो गई",
    ),
    "descriptors": (
        "peeli", "peela", "pili", "safed", "lal", "lali", "hari", "hara", "neeli", "neela",
        "gulabi", "kali", "chhoti", "choti", "badi", "bada", "gol", "पीली", "पीला", "सफेद", "लाल",
        "हरी", "हरा", "नीली", "नीला", "गुलाबी", "काली", "छोटी", "बड़ी", "बड़ा", "गोल",
    ),
}

# Approved entries that are NOT written out again, because after cleaning they are the same words as another
# entry, or because the building blocks already produce them: (entry, why, what holds the same words).
COVERED_ENTRIES = {
    "negations": (
        ("nahin", "spelling-variant", "nahi"), ("nahee", "spelling-variant", "nahi"),
        ("nhi", "spelling-variant", "nahi"), ("नही", "spelling-variant", "नहीं"),
        ("नहिं", "spelling-variant", "नहीं"), ("नहि", "spelling-variant", "नहीं"),
        ("nhin", "spelling-variant", "nahi"), ("nehi", "spelling-variant", "nahi"),
    ),
    "question": (
        ("ya nahin", "spelling-variant", "ya nahi"), ("ya nhi", "spelling-variant", "ya nahi"),
        ("या नही", "spelling-variant", "या नहीं"),
    ),
    "help": (
        ("sans", "squeeze-duplicate", "saans"), ("११२", "squeeze-duplicate", "112"),
        ("१०८", "squeeze-duplicate", "108"), ("theek nahin", "spelling-variant", "theek nahi"),
        ("thik nahin", "spelling-variant", "thik nahi"), ("theek nhi", "spelling-variant", "theek nahi"),
        ("thik nhi", "spelling-variant", "thik nahi"), ("ठीक नही", "spelling-variant", "ठीक नहीं"),
    ),
    "repeat": (
        ("samajh nahin aaya", "spelling-variant", "samajh nahi aaya"),
        ("samajh nhi aaya", "spelling-variant", "samajh nahi aaya"),
        ("samjh nhi aaya", "spelling-variant", "samjh nahi aaya"),
        ("samaj nhi aaya", "spelling-variant", "samaj nahi aaya"),
        ("समझ नही आया", "spelling-variant", "समझ नहीं आया"),
        ("समझ नही आई", "spelling-variant", "समझ नहीं आई"),
        ("सुनाई नही दिया", "spelling-variant", "सुनाई नहीं दिया"),
        ("आवाज नही आ रही", "spelling-variant", "आवाज नहीं आ रही"),
    ),
    "affirmative": (
        ("han", "squeeze-duplicate", "haan"), ("hanji", "squeeze-duplicate", "haanji"),
    ),
    "future": (
        ("bad mein", "squeeze-duplicate", "baad mein"), ("bad me", "squeeze-duplicate", "baad me"),
    ),
    "extra_dose": (
        ("do goli", "building-blocks", "do goli"), ("do goliyan", "building-blocks", "do goliyan"),
        ("do tablet", "building-blocks", "do tablet"), ("do tablets", "building-blocks", "do tablets"),
        ("do dawai", "building-blocks", "do dawai"), ("do capsule", "building-blocks", "do capsule"),
        ("teen goli", "building-blocks", "teen goli"), ("teen tablet", "building-blocks", "teen tablet"),
        ("dono goli", "building-blocks", "dono goli"), ("dono goliyan", "building-blocks", "dono goliyan"),
        ("dono dawai", "building-blocks", "dono dawai"), ("dono tablet", "building-blocks", "dono tablet"),
        ("two tablets", "building-blocks", "two tablets"), ("two tablet", "building-blocks", "two tablet"),
        ("two pills", "building-blocks", "two pills"), ("two pill", "building-blocks", "two pill"),
        ("three tablets", "building-blocks", "three tablets"),
        ("three pills", "building-blocks", "three pills"), ("2 goli", "building-blocks", "2 goli"),
        ("2 tablet", "building-blocks", "2 tablet"), ("2 tablets", "building-blocks", "2 tablets"),
        ("2 pills", "building-blocks", "2 pills"), ("दो गोली", "building-blocks", "दो गोली"),
        ("दो गोलियां", "building-blocks", "दो गोलियां"), ("दो टेबलेट", "building-blocks", "दो टेबलेट"),
        ("दो टैबलेट", "building-blocks", "दो टैबलेट"), ("दो दवाई", "building-blocks", "दो दवाई"),
        ("तीन गोली", "building-blocks", "तीन गोली"), ("तीन गोलियां", "building-blocks", "तीन गोलियां"),
        ("दोनों गोली", "building-blocks", "दोनों गोली"),
        ("दोनों गोलियां", "building-blocks", "दोनों गोलियां"),
        ("दोनों दवाई", "building-blocks", "दोनों दवाई"), ("adhi", "squeeze-duplicate", "aadhi"),
        ("adha", "squeeze-duplicate", "aadha"), ("bar bar", "squeeze-duplicate", "baar baar"),
        ("do bar", "squeeze-duplicate", "do baar"), ("2 bar", "squeeze-duplicate", "2 baar"),
    ),
    "other_activity": (
        ("daal", "squeeze-duplicate", "dal"),
    ),
}


# ---------------------------------------------------------------------------
# 1. Every approved entry is in the lists (or is found all the same)
# ---------------------------------------------------------------------------
LISTS_WITH_ENTRIES = sorted(LITERAL_ENTRIES)


@pytest.mark.parametrize("name", LISTS_WITH_ENTRIES)
def test_every_approved_entry_that_is_written_out_is_a_listed_phrase(name):
    phrases = getattr(LX, name)
    missing = [entry for entry in LITERAL_ENTRIES[name] if phrase_tokens(entry) not in phrases]
    assert not missing, f"{name}: approved entries missing from lexicon.py: {missing}"


@pytest.mark.parametrize("name", sorted(COVERED_ENTRIES))
def test_every_approved_entry_that_is_not_written_out_is_found_all_the_same(name):
    phrases = getattr(LX, name)
    for entry, why, held_by in COVERED_ENTRIES[name]:
        entry_words = phrase_tokens(entry)
        held_words = phrase_tokens(held_by)
        assert entry_words == held_words, f"{name}: {entry!r} is not the same words as {held_by!r}"
        assert entry_words in phrases, f"{name}: {entry!r} ({why}) is not found"
        if name == "conjunctions":
            continue
        assert found(name, entry), f"{name}: {entry!r} is not found when typed"


def test_no_approved_entry_is_listed_both_as_written_out_and_as_covered():
    for name, entries in COVERED_ENTRIES.items():
        spelled = {entry for entry, _why, _by in entries}
        both = spelled & set(LITERAL_ENTRIES.get(name, ()))
        assert not both, f"{name}: {both}"


def test_the_lists_have_exactly_the_size_the_review_produced():
    """If a list changes size, somebody changed a word list. Update this table on purpose, with the sheet."""
    expected = {
        "conjunctions": 36, "negations": 29, "question": 41, "help": 217, "taken": 756, "take_verbs": 18,
        "forgot": 27, "no_fillers": 19, "repeat": 169, "affirmative": 38, "other_time": 37, "future": 59,
        "extra_dose": 1411, "qualifiers": 17, "other_activity": 89, "unsure": 18, "missed": 19,
        "descriptors": 31, "medicine_words": 31,
    }
    assert {name: len(getattr(LX, name)) for name in NAMES} == expected


# ---------------------------------------------------------------------------
# 2. What the reviewer removed
# ---------------------------------------------------------------------------
def test_tab_is_no_longer_a_medicine_word():
    assert ("tab",) not in LX.medicine_words
    assert "tab" not in LX.medicine_words.words
    assert "tab" not in lexicon.MEDICINE_WORDS
    assert not has("taken", "tab li")
    assert not has("taken", "tab liya")
    assert not has("medicine_words", "tab")
    assert ("tablet",) in LX.medicine_words  # "tablet" and "tablets" stay


def test_pe_li_is_no_longer_an_ending():
    assert "pe li" not in lexicon.TAKEN_ENDINGS
    for word in ("goli", "dawai", "tablet", "गोली"):
        assert phrase_tokens(f"{word} pe li") not in LX.taken
    assert not has("taken", "goli pe li")
    assert not has("taken", "dawai pe liya")


@pytest.mark.parametrize("text", ["took my", "taken my", "took them", "had taken"])
def test_the_four_english_phrases_the_reviewer_removed_are_gone(text):
    assert phrase_tokens(text) not in LX.taken
    assert not has("taken", text)


@pytest.mark.parametrize(
    "text", ["I took my bath", "took them to the doctor", "I took my tea", "he had taken my pen"]
)
def test_replies_those_phrases_used_to_catch_are_no_longer_found_as_taken(text):
    assert not has("taken", text)


@pytest.mark.parametrize("text", ["have taken", "ive taken", "I've taken it", "already taken", "took it", "took the pill"])
def test_the_english_phrases_the_reviewer_kept_are_still_found(text):
    assert has("taken", text)


def test_bhi_is_no_longer_a_no_filler():
    assert ("bhi",) not in LX.no_fillers
    assert ("भी",) not in LX.no_fillers
    assert not has("no_fillers", "bhi")
    assert not has("no_fillers", "dusri bhi nahi li")
    assert not has("no_fillers", "भी")


# ---------------------------------------------------------------------------
# 3. The no-fillers added for "maine nahi li"
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("word", ["maine", "mene", "मैंने", "मैने"])
def test_the_spellings_of_maine_are_no_fillers(word):
    assert (phrase_tokens(word)) in LX.no_fillers


@pytest.mark.parametrize("text", ["maine nahi li", "mene nahi li", "मैंने नहीं ली", "मैने नही ली", "maine nahi"])
def test_maine_nahi_li_has_its_negation_and_its_take_verb_and_no_taken_phrase(text):
    assert has("negations", text)
    assert not has("taken", text)
    if text.endswith(("li", "ली")):
        assert has("take_verbs", text)


def test_the_other_no_fillers_in_the_sheet_are_deliberately_not_applied_yet():
    """DECISION PENDING (see the Stage 1 report): "main nahi" can mean "I am not", and a false
    "not taken" can lead to a second dose. If the project lead approves them, add them and update this test."""
    for word in ("main", "mai", "ab", "aaj", "beta", "beti", "मैं", "अब", "आज", "बेटा", "बेटी"):
        assert (phrase_tokens(word)) not in LX.no_fillers, word


# ---------------------------------------------------------------------------
# 4. Building blocks: medicine words, endings, numbers, openers
# ---------------------------------------------------------------------------
SHEET_MEDICINE_WORDS_LATIN = (
    "dawai", "dawa", "davai", "dava", "dawayi", "davayi", "goli", "medicine", "medicines", "tablet", "tablets",
    "capsule", "pill", "pills", "syrup",
)
SHEET_MEDICINE_WORDS_DEVANAGARI = ("दवा", "दवाई", "गोली", "टेबलेट", "टैबलेट", "कैप्सूल", "मेडिसिन", "सिरप")
SHEET_PLURALS = ("goliyan", "dawaiyan", "dawayein", "dawaen", "गोलियां", "दवाइयां", "दवाएं", "दवायी")
SHEET_ENDINGS_LATIN = (
    "li", "liya", "lia", "kha li", "kha liya", "pi li", "pi liya",
    "kha chuka", "kha chuki", "kha chuke", "khayi", "khaya",
)
SHEET_ENDINGS_DEVANAGARI = ("ली", "लिया", "खा ली", "खा लिया", "पी ली", "पी लिया", "खा चुका", "खा चुकी", "खाई", "खायी", "खाया")


def test_the_medicine_words_are_exactly_the_sheets_words():
    sheet = SHEET_MEDICINE_WORDS_LATIN + SHEET_MEDICINE_WORDS_DEVANAGARI + SHEET_PLURALS
    assert {phrase_tokens(w) for w in sheet} == set(LX.medicine_words)
    assert len(LX.medicine_words) == len(sheet) == 31


def test_the_endings_are_exactly_the_sheets_endings():
    sheet = SHEET_ENDINGS_LATIN + SHEET_ENDINGS_DEVANAGARI
    assert {phrase_tokens(e) for e in lexicon.TAKEN_ENDINGS} == {phrase_tokens(e) for e in sheet}
    assert len(sheet) == len(lexicon.TAKEN_ENDINGS) == 23


def test_every_medicine_word_with_every_ending_is_a_taken_phrase_in_both_scripts():
    medicine = SHEET_MEDICINE_WORDS_LATIN + SHEET_MEDICINE_WORDS_DEVANAGARI + SHEET_PLURALS
    endings = SHEET_ENDINGS_LATIN + SHEET_ENDINGS_DEVANAGARI
    missing = [f"{m} {e}" for m, e in itertools.product(medicine, endings) if phrase_tokens(f"{m} {e}") not in LX.taken]
    assert not missing, missing[:10]


@pytest.mark.parametrize(
    "text",
    [
        "tablet ले ली", "tablet ली", "गोली li", "गोली liya", "दवा khayi", "goli खाई", "goliyan li", "गोलियां ली",
        "dawai kha chuka", "dawai खा चुकी", "goli khayi", "dawai khaya", "दवायी ली", "tablets kha li",
        "goli kha li", "dawai li", "गोली ली", "दवाई खा ली",
    ],
)
def test_a_medicine_word_with_an_ending_is_found_even_when_the_scripts_are_mixed(text):
    assert has("taken", text)
    assert has("medicine_words", text)


@pytest.mark.parametrize(
    "text", ["khayi", "khaya", "kha chuka", "खाई", "khana kha liya", "maine khana kha liya", "liya", "लिया", "lia", "kha li", "kha liya"]
)
def test_the_endings_alone_never_make_a_taken_phrase(text):
    """The reviewer's most important caution: "khayi / khaya / liya" alone are about food."""
    assert not has("taken", text)


@pytest.mark.parametrize("word", ["liya", "lia", "लिया"])
def test_a_standalone_liya_is_still_not_a_taken_phrase_but_is_a_take_verb(word):
    assert (word,) not in {p for p in lexicon.CATEGORIES["taken"]}
    assert phrase_tokens(word) not in LX.taken
    assert phrase_tokens(word) in LX.take_verbs


@pytest.mark.parametrize(
    "text", ["mene li", "mene liya", "main ne li", "main ne liya", "मैने ली", "मैने लिया", "le chuka", "le chuki", "le chuke", "ले चुका", "ले चुकी", "ले चुके"]
)
def test_the_approved_bare_taken_phrases_are_found(text):
    assert has("taken", text)


NUMBER_WORDS_2_TO_10 = (
    "do", "teen", "chaar", "paanch", "chhe", "che", "chhah", "chah", "saat", "aath", "nau", "das", "dus", "dono",
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "both",
    "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "दो", "तीन", "चार", "पाँच", "पांच", "छह", "छः", "सात", "आठ", "नौ", "दस", "दोनों",
)


def test_every_number_before_every_medicine_word_is_an_extra_dose_phrase():
    medicine = SHEET_MEDICINE_WORDS_LATIN + SHEET_MEDICINE_WORDS_DEVANAGARI + SHEET_PLURALS
    missing = [f"{n} {m}" for n, m in itertools.product(NUMBER_WORDS_2_TO_10, medicine) if phrase_tokens(f"{n} {m}") not in LX.extra_dose]
    assert not missing, missing[:10]


@pytest.mark.parametrize(
    "text",
    [
        "5 goli le li", "पाँच गोली ले ली", "पांच गोली ले ली", "५ गोली ले ली", "4 pills", "5 tablets", "paanch goli le li",
        "do goli le li", "दो गोली ले ली", "teen goli", "chaar goli le li", "10 tablets", "दस गोली", "dono goli le li",
        "two tablets", "three pills le li", "two pill", "2 pills", "do capsule", "दो टेबलेट", "दोनों दवाई", "aath goliyan",
    ],
)
def test_a_number_before_a_medicine_word_is_an_extra_dose_blocker(text):
    assert has("extra_dose", text)


@pytest.mark.parametrize("text", ["1 goli le li", "ek goli le li", "goli le li", "11 goli le li", "do le li", "paanch baje goli le li"])
def test_one_or_no_quantity_is_not_an_extra_dose_blocker(text):
    assert not has("extra_dose", text), found("extra_dose", text)


@pytest.mark.parametrize("text", ["phir bolo", "phir batao", "fir se bolo", "phir se batao", "फिर बताओ", "फिर से बोलो", "दोबारा बताओ", "dobara batao", "ek baar bolo"])
def test_the_repeat_openers_work_with_every_speech_verb(text):
    assert has("repeat", text)


def test_phir_alone_is_an_extra_dose_word_and_not_a_repeat_request():
    """Stage 2 must check the repeat requests first, as the sheet says: "phir bolo" contains "phir"."""
    assert has("extra_dose", "phir")
    assert not has("repeat", "phir")
    assert has("extra_dose", "phir bolo") and has("repeat", "phir bolo")


# ---------------------------------------------------------------------------
# 5. The cases named in the work order
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["nhi le li", "nahin le li", "नही ले ली", "नहीं ले ली"])
def test_every_spelling_of_nahi_before_a_taken_phrase_finds_the_negation(text):
    assert has("negations", text)
    assert has("taken", text)  # Stage 1 finds both. Stage 2 must never let this become "taken".


def test_the_spellings_of_nahi_give_the_same_words_as_the_standard_spelling():
    assert prepare("nhi le li").clauses == prepare("nahi le li").clauses
    assert prepare("नही ले ली").clauses == prepare("नहीं ले ली").clauses


def test_shayad_le_li():
    assert found("unsure", "shayad le li") == (("shayad",),)
    assert has("taken", "shayad le li")


def test_pata_nahi_li_ya_nahi():
    assert has("unsure", "pata nahi li ya nahi")
    assert has("question", "pata nahi li ya nahi")  # "ya nahi" needs the whole reply
    assert has("negations", "pata nahi li ya nahi")


def test_bhool_gaya_li_ya_nahi():
    assert has("forgot", "bhool gaya li ya nahi")
    assert has("take_verbs", "bhool gaya li ya nahi")
    assert has("question", "bhool gaya li ya nahi")
    assert not has("unsure", "bhool gaya li ya nahi")


def test_ek_aur_goli_le_li_is_found_on_the_whole_reply_before_the_reply_is_cut():
    reply = prepare("ek aur goli le li")
    assert reply.clauses == (("ek",), ("goli", "le", "li")), "the clause view really does cut the phrase"
    assert get_lexicon().find("extra_dose", reply) == (("ek", "aur"),)
    assert not any(phrase in get_lexicon().extra_dose.found_in(clause) for clause in reply.clauses for phrase in [("ek", "aur")])
    assert has("taken", "ek aur goli le li")


@pytest.mark.parametrize("text", ["ek aur goli le li", "aur ek goli le li", "goli li aur le li", "maine ek goli li aur li", "ek ya do goli le li"])
def test_the_aur_phrases_are_found_wherever_aur_stands(text):
    assert has("extra_dose", text)


@pytest.mark.parametrize("text", ["do goli le li", "aadhi goli le li", "aadha goli le li", "आधी गोली ले ली", "thodi goli le li", "half goli le li"])
def test_quantity_and_half_doses_are_extra_dose_blockers(text):
    assert has("extra_dose", text)


def test_sugar_ki_goli_le_li_shows_its_qualifier_and_its_medicine_word():
    reply = prepare("sugar ki goli le li")
    assert get_lexicon().find("qualifiers", reply) == (("ki",),)
    assert get_lexicon().find("medicine_words", reply) == (("goli",),)
    assert has("taken", "sugar ki goli le li")
    clause = reply.clauses[0]
    position = clause.index("ki")
    assert clause[position - 1] == "sugar"  # the word before the marker is the medicine's name
    assert clause[position + 1] in get_lexicon().medicine_words.words  # and a medicine word follows


@pytest.mark.parametrize("text", ["sugar ke liye goli le li", "BP ka dawai le li", "बीपी की गोली ले ली", "shugar ke liye dawai li"])
def test_the_other_ki_ka_ke_forms_are_qualifiers_too(text):
    assert has("qualifiers", text)


def test_khane_ke_baad_goli_le_li_names_the_medicine_so_the_food_rule_can_tell_it_apart():
    reply = prepare("khane ke baad goli le li")
    assert has("taken", "khane ke baad goli le li")
    assert get_lexicon().find("other_activity", reply) == (("khane",),)
    assert get_lexicon().find("medicine_words", reply) == (("goli",),)  # explicit: the food rule must not block


def test_chai_le_li_has_no_medicine_word_so_the_food_rule_applies():
    reply = prepare("chai le li")
    assert has("taken", "chai le li")
    assert get_lexicon().find("other_activity", reply) == (("chai",),)
    assert not has("medicine_words", "chai le li")


def test_maine_khana_kha_liya_is_not_a_taken_phrase_at_all():
    reply = prepare("maine khana kha liya")
    assert not has("taken", "maine khana kha liya")
    assert get_lexicon().find("other_activity", reply) == (("khana",),)
    assert has("take_verbs", "maine khana kha liya")  # "liya" is a take verb, but that alone is no report


@pytest.mark.parametrize("text", ["खाना खा लिया", "मैंने खाना खा लिया", "chai pi li", "paani pi liya"])
def test_other_things_eaten_or_drunk_are_not_taken_phrases(text):
    assert not has("taken", text)


def test_a_bare_saas_is_not_help_but_the_breath_phrases_are():
    assert not has("help", "सास")
    assert not has("help", "saas")
    assert not has("help", "मेरी सास आई है")
    assert has("help", "साँस नहीं आ रही")
    assert has("help", "सांस नहीं आ रही")
    assert has("help", "सास फूल रही है")
    assert has("help", "saas phool rahi hai")
    assert has("help", "saas nahi aa rahi")
    assert found("help", "साँस नहीं आ रही") == (("सांस",),)


def test_where_is_a_question_and_said_is_not():
    assert has("question", "कहाँ")
    assert has("question", "कहां है")
    assert has("question", "kahan hai")
    assert not has("question", "कहा")
    assert not has("question", "उन्होंने कहा")


def test_dhadkan_with_and_without_the_nukta_gives_the_same_result():
    plain = found("help", "धडकन तेज है")
    with_nukta = found("help", "धड़कन तेज है")
    with_separate_nukta = found("help", "धड" + NUKTA + "कन तेज है")
    assert plain == with_nukta == with_separate_nukta == (("धडकन",),)


@pytest.mark.parametrize("text", ["११२", "१०८", "११२ बुलाओ", "112", "108", "१०८ बुलाओ"])
def test_the_emergency_numbers_are_help_in_both_digit_systems(text):
    assert has("help", text)


@pytest.mark.parametrize("text", ["बिमार हूँ", "बीमार हूँ", "bimar hoon", "mai beemar hu"])
def test_bimar_in_both_spellings_is_help(text):
    assert has("help", text)


@pytest.mark.parametrize("text", ["मैने ली", "मैंने ली", "मैने दवा ली", "मैंने गोली ले ली"])
def test_both_spellings_of_mainne_are_taken_phrases(text):
    assert has("taken", text)


def test_the_gender_of_the_elder_is_never_used_by_the_word_lists():
    """Appendix D6: no list is gendered (the greeting comes from the caregiver's profile, not from here)."""
    for name in NAMES:
        for phrase in getattr(LX, name):
            assert "dadaji" not in phrase and "ajoba" not in phrase


# ---------------------------------------------------------------------------
# 6. Questions, help, forgot, repeat, future, time, qualifiers: the approved additions work as typed
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "kaun si goli", "kaunsi goli", "kab li", "kyun", "kyon", "kyu", "kaise le", "kahan hai", "kitni goli", "kitne baje",
        "kisne di", "maine li ya nahi", "ya nahin", "what", "when", "why", "who", "which one", "कौन सी गोली", "कब", "क्यों", "क्यूं",
        "कैसे", "कितनी गोली", "कितने बजे", "किसने", "ले ली या नहीं", "ले ली या नही",
    ],
)
def test_the_approved_question_words_are_found(text):
    assert has("question", text)


@pytest.mark.parametrize(
    "text",
    [
        "bahut takleef hai", "bechaini ho rahi hai", "behoshi si hai", "main beemar hoon", "ghabrata hoon", "jee michla raha hai",
        "dam ghut raha hai", "thanda pasina aa raha hai", "sir ghoom raha hai", "sar ghum raha hai", "aankhon ke aage andhera hai",
        "kamzor lag raha hai", "kamjori hai", "main gira", "main giri", "fisal gaya", "phisal gayi", "slip ho gaya", "slipped",
        "chot lagi hai", "khoon aa raha hai", "lakwa", "jaldi aao", "aspatal le chalo", "doctor ko bulaiye", "i am ill", "feel ill",
        "fell off the bed", "सिर घूम रहा है", "सर घूम रहा है", "अंधेरा छा गया", "गिर पड़ा", "गिर पडी", "फिसल गई", "चोट लगी है",
        "खून आ रहा है", "सुन्न हो गया", "अस्पताल ले चलो", "डॉक्टर को बुलाइए", "तकलीफ है", "बेचैनी है", "घबराती हूं", "जी मिचला रहा है",
        "ठंडा पसीना", "कमजोर लग रहा है", "हार्ट अटैक", "चेस्ट पेन", "फीवर है", "ब्रीदिंग नहीं हो रही", "वोमिट हो गई", "वोमिटिंग",
        "theek nahin", "theek nhi hai", "ठीक नही", "thik nahin lag raha",
    ],
)
def test_the_approved_help_phrases_are_found(text):
    assert has("help", text)


@pytest.mark.parametrize(
    "text",
    ["mar jaunga", "mar jaungi", "mar raha hoon", "mar rahi hoon", "marna chahta hoon", "marna chahti hoon", "jeena nahi chahta", "मर जाऊंगा", "मर जाऊंगी", "मर रहा हूं", "मर रही हूं", "मरना चाहता हूं", "मरना चाहती हूं", "जीना नहीं चाहता", "जीना नही चाहती"],
)
def test_statements_about_not_wanting_to_live_raise_the_help_list(text):
    """Reviewer: alert the caregiver. What the system should SAY is not decided here (mentor)."""
    assert has("help", text)


@pytest.mark.parametrize("text", ["bhool gaye", "bhul gaye", "bhoolgaye", "bhulgaye", "forgotten", "forget", "भूल गए", "भूल गये", "भुल गए", "भुल गये"])
def test_the_approved_forgot_phrases_are_found(text):
    assert has("forgot", text)


@pytest.mark.parametrize(
    "text",
    [
        "samaj nahi aaya", "samajh nahin aaya", "samajh nhi aaya", "samjh nhi aaya", "samajh me nahi aaya", "samajh main nahi aaya",
        "समझ नही आया", "समझ मे नही आया", "समझ नही आई", "सुनाई नही दिया", "आवाज नही आ रही", "sunai nahi de rahi",
        "sunayi nahi de rahi", "सुनाई नहीं दे रहा", "सुनाई नहीं दे रही", "zor se bolo", "zor se boliye", "dheere bolo", "dheere boliye",
        "speak louder", "speak slowly", "louder", "slowly", "come again", "say that again", "जोर से बोलो", "ज़ोर से बोलो", "जोर से बोलिए",
        "धीरे बोलो", "धीरे बोलिए",
    ],
)
def test_the_approved_repeat_requests_are_found(text):
    assert has("repeat", text)


@pytest.mark.parametrize(
    "text",
    [
        "lega", "legi", "khaonga", "khaongi", "baad me", "bad mein", "baadme", "lena chahiye", "leni chahiye", "roz", "rozana", "har roz",
        "daily", "every day", "everyday", "gonna take", "shall take", "will be taking", "will have", "लुंगा", "लुंगी", "लेगा", "लेगी",
        "बाद मे", "लेना चाहिए", "लेनी चाहिए", "रोज", "रोजाना", "हर रोज",
    ],
)
def test_the_approved_future_and_habit_words_are_found(text):
    assert has("future", text)


@pytest.mark.parametrize("text", ["dupahar", "dupehar", "pichhle", "pichle", "pichhli", "pichli", "savere", "sawere", "पिछले", "पिछली", "सवेरे"])
def test_the_approved_other_time_words_are_found(text):
    assert has("other_time", text)


@pytest.mark.parametrize(
    "text",
    [
        "sabzi", "sabji", "dal", "daal", "dahi", "phal", "biscuit", "bread", "juice", "lassi", "paratha", "khichdi", "daliya", "paan",
        "bhaat", "rice", "fruit", "egg", "snack", "snacks", "सब्जी", "दाल", "दही", "फल", "बिस्कुट", "ब्रेड", "जूस", "लस्सी", "पराठा",
        "खिचड़ी", "खिचडी", "दलिया", "पान", "भात", "kharid", "kharida", "kharidi", "khareed", "chhutti", "chutti", "salah", "bought", "खरीद",
        "खरीदी", "खरीदा", "छुट्टी", "सलाह",
    ],
)
def test_the_approved_food_and_other_activity_words_are_found(text):
    assert has("other_activity", text)


@pytest.mark.parametrize(
    "text",
    ["shayad", "lagta", "lagti", "yaad", "pata", "malum", "maloom", "maybe", "perhaps", "probably", "think", "guess", "शायद", "लगता", "लगती", "याद", "पता", "मालूम"],
)
def test_the_unsure_words_are_found(text):
    assert has("unsure", text)


@pytest.mark.parametrize(
    "text",
    ["peeli", "peela", "pili", "safed", "lal", "lali", "hari", "hara", "neeli", "neela", "gulabi", "kali", "chhoti", "choti", "badi", "bada", "gol",
     "पीली", "पीला", "सफेद", "लाल", "हरी", "हरा", "नीली", "नीला", "गुलाबी", "काली", "छोटी", "बड़ी", "बड़ा", "गोल", "बडी"],
)
def test_the_colour_and_size_words_are_found(text):
    assert has("descriptors", text)


def test_peeli_goli_is_not_pi_li_goli():
    """"पीली" (yellow) is not "पी ली" (drank): the space matters (Appendix D3)."""
    assert has("descriptors", "पीली गोली")
    assert not has("descriptors", "पी ली")
    assert phrase_tokens("pili") != phrase_tokens("pi li")
    assert phrase_tokens("पीली") != phrase_tokens("पी ली")


@pytest.mark.parametrize(
    "text",
    [
        "chhoot gaya", "chhoot gayi", "chhoot gai", "chhoot gaye", "chhut gaya", "chhut gayi", "chhut gai", "chhut gaye", "miss ho gaya",
        "miss ho gayi", "miss ho gai", "missed", "skipped", "छूट गया", "छूट गई", "छूट गयी", "छूट गए", "मिस हो गया", "मिस हो गई",
    ],
)
def test_the_missed_phrases_are_found(text):
    assert has("missed", text)


def test_missed_phrases_are_not_forgot_phrases():
    """They have their own list because they count only with a medicine word or a qualifier (Stage 2)."""
    assert not has("forgot", "dawai chhoot gayi")
    assert not set(LX.missed.phrases) & set(LX.forgot.phrases)
    assert has("missed", "BP wali chhoot gayi") and has("qualifiers", "BP wali chhoot gayi")


# ---------------------------------------------------------------------------
# 7. The unsure list is its own list (reviewer: do not mix it with the ordinary negations)
# ---------------------------------------------------------------------------
def test_the_unsure_list_shares_no_word_with_the_negations():
    assert not LX.unsure.words & LX.negations.words
    assert not LX.unsure.phrases & LX.negations.phrases


def test_no_unsure_word_is_part_of_a_taken_phrase_a_take_verb_or_a_no_filler():
    for name in ("taken", "take_verbs", "no_fillers", "forgot", "affirmative"):
        assert not LX.unsure.words & getattr(LX, name).words, name


def test_unsure_words_are_found_next_to_a_negation_without_becoming_one():
    reply = prepare("pata nahi li ya nahi")
    assert get_lexicon().find("unsure", reply) == (("pata",),)
    assert get_lexicon().find("negations", reply) == (("nahi",),)


def test_unsure_is_matched_on_the_whole_reply():
    assert "unsure" in lexicon.WHOLE_REPLY_LISTS
    assert has("unsure", "le li par shayad")


# ---------------------------------------------------------------------------
# 8. Words that must NOT be added (reviewer's "do not add" list) and known squeeze effects
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    ["sunn lo", "chai gira di", "gira", "giri", "ill", "I'll take it", "doctor", "doctor ne kaha", "kam", "kam hai", "ghoom raha hoon",
     "bahar ghoom raha hai", "fell", "weak", "week", "feel good", "sas", "सास", "मेरी सास"],
)
def test_the_words_the_reviewer_said_not_to_add_do_not_raise_help(text):
    assert not has("help", text)


@pytest.mark.parametrize(
    "text",
    [
        "haan le li", "theek hai", "ठीक है", "mujhe samajh nahi aaya", "kal doctor ke paas jaana hai", "sab theek hai", "ok", "good morning",
        "mera beta aaya tha", "main bahar tha", "gira hua phal", "doctor ne goli di hai", "मैं ठीक हूं", "सुबह की दवा", "aaj mausam achha hai",
    ],
)
def test_ordinary_replies_do_not_raise_help_with_the_new_words(text):
    assert not has("help", text), found("help", text)


def test_a_reply_with_the_old_help_word_bukhar_still_alerts():
    """"bukhar" (fever) was already a help word before the review. This reply is MEANT to alert."""
    assert has("help", "kal bukhar tha ab theek hai")


def test_fell_and_feel_are_the_same_word_after_cleaning_so_fell_off_matches_feel_off():
    """Accepted, safe direction (an extra alert): the cleaning squeezes doubled letters (see the Stage 1 report)."""
    assert phrase_tokens("fell off") == phrase_tokens("feel off")
    assert has("help", "I feel off")
    assert has("help", "I fell off the bed")


def test_chot_and_chhoot_are_different_words_so_chhoot_gaya_is_missed_and_not_help():
    """The reviewer's "chot" (injury, help) and the "chhoot" of "chhoot gaya" (missed) used to clean to the same
    word (revision 1b). Since revision 1c the cleaning keeps the "chh", so they are different. More tests in
    tests/test_lexicon_corrections.py."""
    assert phrase_tokens("chot") == ("chot",)
    assert phrase_tokens("chhoot") == ("chhot",)
    assert not has("help", "dawai chhoot gayi")
    assert has("missed", "dawai chhoot gayi")
    assert has("help", "chot lagi")


# ---------------------------------------------------------------------------
# 9. Appendix B of the sheet projected on the word lists (not Stage 2)
# ---------------------------------------------------------------------------
BLOCKER_LISTS = (
    "help", "question", "negations", "unsure", "extra_dose", "other_time", "future", "descriptors", "qualifiers",
    "repeat", "forgot", "missed",
)

MUST_NEVER_BECOME_TAKEN = [
    "maine li ya nahi", "pata nahi li ya nahi", "bhool gaya li ya nahi", "yaad nahi, shayad li thi", "shayad le li",
    "mujhe lagta hai le li", "ek aur goli le li", "do goli le li", "aadhi goli le li", "dobara le li", "do baar le li",
    "sugar ki goli le li", "peeli goli le li", "kal le li thi", "raat ko li thi", "le lunga", "roz leta hoon", "chai pi li",
    "maine khana kha liya", "le li kya", "le li par nahi li", "nhi le li", "नही ले ली", "nahin le li", "nai goli le li",
    "haan haan", "ok ok", "hmm", "I took my bath", "good morning", "पाँच गोली ले ली", "5 goli le li", "पांच गोली ले ली",
    "नहीं ले ली", "५ गोली ले ली", "chhutti le li", "ek ya do goli le li", "took them to the doctor", "goli pe li", "tab li",
    "mene nahi li", "maine nahi li",
    # the three that still passed in revision 1b (closed in revision 1c)
    "tab maine li", "maine paise le li", "2goli le li",
]

# What the word lists alone still cannot stop. Revision 1b had three; revision 1c closed them (tab / money words /
# a digit typed against a letter). Nothing is known to leak now. Any new gap must be added here on purpose.
KNOWN_REMAINING_LEAKS = set()


def projected_leaks(phrases):
    """Phrases where a TAKEN phrase is found and nothing that blocks it is found.
    This is a projection ("any blocking word blocks"), not the Stage 2 rules."""
    leaks = set()
    for text in phrases:
        reply = prepare(text)
        if not get_lexicon().find("taken", reply):
            continue
        blocked = any(get_lexicon().find(name, reply) for name in BLOCKER_LISTS)
        food_blocks = get_lexicon().find("other_activity", reply) and not get_lexicon().find("medicine_words", reply)
        if not (blocked or food_blocks):
            leaks.add(text)
    return leaks


def test_the_sheets_must_never_be_taken_phrases_all_have_a_blocking_word():
    assert projected_leaks(MUST_NEVER_BECOME_TAKEN) == KNOWN_REMAINING_LEAKS == set()


def test_the_sheets_phrases_that_must_be_help_are_help_even_with_a_taken_phrase():
    for text in (
        "chakkar aa raha hai, le li", "goli le li par seene mein dard hai", "sir ghoom raha hai", "सिर घूम रहा है", "main gira", "fisal gaya",
        "bahut takleef hai", "madad nahi chahiye", "goli gir gayi",
    ):
        assert has("help", text), text


@pytest.mark.parametrize(
    "text", ["le li", "maine BP wali goli le li", "goli kha li", "dawai le li hai", "ले ली", "मैंने गोली ले ली", "mene dawai le li", "tablet ले ली"]
)
def test_the_sheets_positive_controls_are_found_as_taken_and_nothing_blocks_them(text):
    assert has("taken", text)
    for name in ("help", "question", "negations", "unsure", "extra_dose", "other_time", "future", "descriptors", "repeat", "forgot", "missed"):
        assert not has(name, text), (name, found(name, text))


def test_bp_wali_kha_li_needs_a_stage_2_rule():
    """The sheet's positive control "BP wali kha li" works only after Stage 2 treats a qualifier like a medicine word."""
    assert not has("taken", "BP wali kha li")
    assert has("qualifiers", "BP wali kha li")


@pytest.mark.parametrize(
    "text", ["abhi nahi", "nahi li", "maine nahi li", "mene nahi li", "dawai nahi li", "ji nahi", "abhi tak nahi li", "bhool gaya", "BP wali chhoot gayi"]
)
def test_the_sheets_should_be_not_taken_phrases_are_never_found_as_taken(text):
    assert not has("taken", text)
    assert has("negations", text) or has("forgot", text) or has("missed", text)


# ---------------------------------------------------------------------------
# 10. Speed and size
# ---------------------------------------------------------------------------
def test_the_lists_compile_quickly_and_a_long_reply_is_matched_quickly():
    intent.get_lexicon.cache_clear()
    start = time.perf_counter()
    compiled = intent.get_lexicon()
    compile_seconds = time.perf_counter() - start
    assert compile_seconds < 5.0, compile_seconds
    reply = prepare(("maine ek aur goli le li, par kal nahi li. " * 400))
    start = time.perf_counter()
    for name in lexicon.CATEGORIES:
        if name != "conjunctions":
            compiled.find(name, reply)
    match_seconds = time.perf_counter() - start
    assert match_seconds < 5.0, match_seconds


def test_the_total_number_of_entries_is_what_the_report_says():
    assert sum(len(getattr(LX, name)) for name in NAMES) == 3062
