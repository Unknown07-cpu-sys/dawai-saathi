"""The Hindi and English word lists for reading a typed elder reply (Milestone 4, Stage 1).

THIS FILE IS DATA ONLY. It decides nothing. Stage 2 will use these lists, in a fixed order of
rules, to decide what a reply means. Everything here can be read and corrected by a person who
reads Hindi. You do not need to know Python: each list is a row of words inside quotation marks.

HOW TO READ AN ENTRY
  - An entry is one word or a short phrase: "le li" means the words "le" and "li" next to each
    other, in that order.
  - Capital letters, punctuation and doubled letters do not matter: "Nahiii!" is the same as
    "nahi". The one exception is the Hindi "chh", which keeps its two h: "chhoot" (slipped away)
    is NOT "chot" (injury), and "chhoti", "choti", "chhutti", "chutti", "pichhle", "pichle" are
    different spellings that must each be written out. Devanagari "हाँ" and "हां" are the same.
    Devanagari digits are the same as ordinary digits, and a digit typed against a letter is two
    words ("2goli" is "2 goli"). The dot under a letter (nukta) is ignored only for ज फ ख ड ढ.
    See app/services/intent.py for the exact rules.
  - Other spellings of "nahi" (nhi, nahin ...) are rewritten to "nahi" before matching: see
    SPELLING_VARIANTS. A phrase is therefore written once, with the standard spelling.
  - Two entries that look identical after that cleaning count as a duplicate, and a test fails.
    That is why a few words approved by the reviewer are not written out again: they are listed in
    a comment under their list, and a test proves that they are found all the same.
  - Spellings are matched exactly. There is no guessing. A spelling that is not listed is not
    recognised, and "not recognised" always means "ask again", never "taken".

THE ONE RULE THAT MATTERS MOST
  A word may only be added to TAKEN_PHRASES if it can ONLY mean "I took my medicine".
  Every doubtful word belongs in a list that leads to "ask again" instead.

WHICH DIRECTION IS SAFE (reviewer's table, 19 Nov 2026)
  Removing a word from TAKEN, TAKE_VERBS, FORGOT, NO_FILLERS, REPEAT or AFFIRMATIVE is safe.
  Removing a word from a list that BLOCKS a "taken" or raises an alert (negations, question, help,
  other time, future, extra dose, qualifiers, food, unsure) is NOT safe: a false "taken" could get
  through, or an emergency could be missed. Adding to those lists is the safe direction.

STATUS: the first draft plus the changes proposed in the reviewer's sheet of 19 Nov 2026
  (M4_PHRASE_REVIEW_approved.md) are applied (Stage 1b), and the project lead's corrections of
  23 Nov 2026 (revision 1c: "chh" kept, "tab", money words). The sheet's "Approved by" line is
  still blank, and the items tagged [native] still need a person who reads Hindi daily to confirm
  spellings and usage before Stage 2 starts.
  Pending a Hindi reviewer: the Devanagari ending "खा चुके" is NOT in TAKEN_ENDINGS yet.
  Marathi is NOT in this file. It will live in lexicon_mr.py, and only after a Marathi-speaking
  reviewer has checked every phrase (decision 1).
"""


def _product(first_parts, second_parts):
    """Every first part followed by every second part: ("a", "b") x ("x",) -> ("a x", "b x")."""
    return tuple(f"{first} {second}" for first in first_parts for second in second_parts)


# ---------------------------------------------------------------------------
# 1. CONJUNCTIONS
#    Joining words. A reply is cut into clauses at these words, and each clause is judged alone,
#    so "le li, nahi li" and "le li par nahi li" are two statements. The joining word itself is
#    not part of any clause.
#    Do not use these words inside a phrase of a list that is matched clause by clause: the phrase
#    could never match (intent.get_lexicon() refuses it). The lists named in WHOLE_REPLY_LISTS (at
#    the end of this file) are the exception: they are matched on the whole reply, joining words
#    included.
# ---------------------------------------------------------------------------
CONJUNCTIONS = (
    # Hindi, Latin letters
    "aur", "par", "lekin", "magar", "parantu", "kintu", "ya",
    # English
    "but", "and", "or", "however",
    # Hindi, Devanagari
    "और", "पर", "लेकिन", "मगर", "परंतु", "परन्तु", "किंतु", "किन्तु", "या",
    # added after the review (19 Nov 2026): more joining words, Latin letters
    "pr", "lekn", "kyunki", "kyuki", "kyonki", "isliye", "jabki", "halanki", "balki", "warna",
    # added after the review (19 Nov 2026): more joining words, Devanagari
    "क्योंकि", "इसलिए", "जबकि", "हालांकि", "बल्कि", "वरना",
)


# ---------------------------------------------------------------------------
# SPELLING_VARIANTS - other spellings of "nahi". Before any matching, every variant below is
#    replaced by its standard spelling, in the lists and in the typed reply alike. A phrase is
#    therefore written only once: "theek nhi" and "theek nahin" are found by the phrase
#    "theek nahi", and "ठीक नही" by "ठीक नहीं". Latin letters and Devanagari are kept apart.
#    Each line is (standard spelling, (variants ...)). Reviewer's list 2.
# ---------------------------------------------------------------------------
SPELLING_VARIANTS = (
    ("nahi", ("nahin", "nahee", "nhi", "nhin", "nehi")),
    ("नहीं", ("नही", "नहिं", "नहि")),
)


# ---------------------------------------------------------------------------
# 2. NEGATIONS
#    Words that mean "no" or "not". A reply with a negation can never become "taken".
#    The other spellings of "nahi" are in SPELLING_VARIANTS above.
#    Left out on purpose: "na" and "न" (also a tag word: "le li na?"), "nai" (also means "new":
#    it is in EXTRA_DOSE_WORDS), "mat" (an order, not a statement).
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
NEGATIONS = (
    # Hindi, Latin letters
    "nahi",
    # English
    "no", "not", "never", "nope", "nah", "didnt", "havent", "hasnt", "dont", "doesnt", "wasnt",
    "wont", "cant", "cannot",
    # Hindi, Devanagari
    "नहीं",
    # added after the review, Latin letters
    "isnt", "arent", "hadnt", "wouldnt", "couldnt", "shouldnt", "neither", "nor", "none",
    "nothing", "without", "bina",
    # added after the review, Devanagari
    "बिना",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   nahin, nahee, nhi, नही, नहिं, नहि

# ---------------------------------------------------------------------------
# 3. QUESTION_PHRASES
#    The reply is a question, not a report. "Maine BP wali goli li kya?" must never be recorded
#    as "taken". A question mark is detected separately, but some speech recognisers never
#    return one, so it is not relied on.
#    "ya nahi" ("... or not?") is a question without "kya": "maine li ya nahi".
#    NOT added on purpose: a bare "batao / bataiye / bolo / bata do". They are part of the repeat
#    requests (list 9) and would turn "dobara batao" into a history question.
#    Matched on the WHOLE reply (see WHOLE_REPLY_LISTS): "ya" is a joining word.
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
QUESTION_PHRASES = (
    # first draft
    "kya", "क्या", "did i", "have i", "do i", "am i", "was i", "can i", "should i",
    # added after the review, Latin letters
    "kaun", "kaunsi", "kaunsa", "kab", "kyun", "kyon", "kyu", "kaise", "kahan", "kitni", "kitne",
    "kisne", "ya nahi", "what", "when", "why", "who", "which",
    # added after the review, Devanagari
    "कौन", "कौनसी", "कौनसा", "कौन सी", "कौन सा", "कब", "क्यों", "क्यूं", "कैसे", "कहां", "कितनी",
    "कितने", "किसने", "या नहीं",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   ya nahin, ya nhi, या नही

# ---------------------------------------------------------------------------
# 4. HELP_PHRASES
#    Help, danger or feeling unwell. This list has the HIGHEST priority: if a reply contains any
#    of these, the caregiver is alerted, even if the reply also says "le li" and even if the help
#    word is negated ("madad nahi chahiye"). This over-alerting is a deliberate decision
#    (Milestone 4 decision 5). The words are matched, never interpreted: Dawai Saathi does not
#    diagnose and does not give medical advice. Removing a word here is NOT safe.
#    Known cost: a medicine whose own spoken name contains one of these words ("dard ki goli",
#    "bukhar ki dawai", "kamzori ki dawai") will alert on every reply, and "goli gir gayi" (the
#    pill fell) alerts as "gir gayi". The reviewer suggests checking the caregiver's spoken name when
#    it is entered (M2 form: not part of this stage) and showing the heard words in the alert.
#    Left out on purpose (reviewer): "sunn" (squeezes to "sun", listen), a bare "saas"/"सास"
#    (mother-in-law: the dot of the word for breath must not be guessed), a bare "gira" / "giri"
#    ("chai gira di"), a bare "ghoom raha" (out for a walk), a bare "ill" ("I'll" becomes "ill"),
#    a bare "doctor", "kam" (squeezed from "kaam", work). "fell" and "weak" alone are not listed
#    either: the cleaning squeezes doubled letters, so "fell" = "feel" and "weak" = "week". For the
#    same reason the added "fell off / fell over / fell from / fell in" also match "feel off ...".
#    The Devanagari digits of 112 and 108 need no entry: they become ordinary digits first.
#    "chot" (injury) is a different word from the "chhoot" of "chhoot gaya" (MISSED_PHRASES): the
#    cleaning keeps the "chh" (revision 1c). A "choot gaya" typed without the h is "chot" and alerts.
#    Matched on the WHOLE reply (see WHOLE_REPLY_LISTS).
# ---------------------------------------------------------------------------
HELP_PHRASES = (
    # Hindi, Latin letters
    "bachao", "bachaiye", "madad", "madat", "sahayata", "chakkar", "dard", "bukhar", "ulti",
    "ghabrahat", "ghabra", "behosh", "bimar", "kamzori", "saans", "dhadkan", "seene", "seena",
    "tabiyat", "tabiat", "tabyat", "gir gaya", "gir gayi", "gir gai", "girgaya", "girgayi",
    "doctor bulao", "doctor ko bulao", "doctor chahiye", "hospital chalo", "hospital le chalo",
    "theek nahi", "thik nahi", "112", "108",
    # English
    "help", "sos", "emergency", "ambulance", "unwell", "sick", "dizzy", "dizziness", "faint",
    "fainting", "fainted", "vomit", "vomiting", "nausea", "nauseous", "fever", "breathless",
    "breathe", "breathing", "bleeding", "fallen", "fell down", "pain", "uneasy", "weakness",
    "feel weak", "feeling weak", "not well", "not feeling well", "dont feel well", "not feel well",
    "feeling bad", "feel bad", "heart attack",
    # Hindi, Devanagari
    "बचाओ", "बचाइए", "मदद", "सहायता", "हेल्प", "इमरजेंसी", "एमरजेंसी", "एम्बुलेंस", "एंबुलेंस",
    "चक्कर", "दर्द", "बुखार", "उल्टी", "घबराहट", "घबरा", "बेहोश", "बीमार", "कमजोरी", "सांस",
    "धड़कन", "सीने", "सीना", "तबीयत", "तबियत", "गिर गया", "गिर गई", "गिर गयी", "डॉक्टर बुलाओ",
    "डॉक्टर को बुलाओ", "डॉक्टर चाहिए", "हॉस्पिटल चलो", "ठीक नहीं",
    # added after the review: how people say dizzy, fell, in trouble, Latin letters
    "takleef", "taklif", "bechaini", "bechain", "behoshi", "beemar", "ghabrata", "ghabrati",
    "michla", "michlana", "jee michla", "dam ghut", "dum ghut", "thanda pasina", "sir ghoom",
    "sar ghoom", "sir ghum", "sar ghum", "andhera chha", "aankhon ke aage andhera",
    "kamzor lag raha", "kamzor lag rahi", "kamjori", "gir pada", "gir padi", "gir gaye",
    "main gira", "main giri", "fisal gaya", "fisal gayi", "phisal gaya", "phisal gayi",
    "slip ho gaya", "slip gaya", "slip gayi", "slipped", "chot", "chot lagi", "khoon", "khun",
    "lakwa", "jaldi aao", "jaldi bulao", "aspatal chalo", "aspatal le chalo", "doctor bulaiye",
    "doctor ko bulaiye", "doctor ko phone", "im ill", "i am ill", "feel ill", "feeling ill",
    "fell off", "fell over", "fell from", "fell in",
    # added after the review: how people say dizzy, fell, in trouble, Devanagari
    "तकलीफ", "बेचैनी", "बेहोशी", "घबराता", "घबराती", "मिचला", "मिचलाना", "जी मिचला", "दम घुट",
    "ठंडा पसीना", "सिर घूम", "सर घूम", "अंधेरा छा", "कमजोर लग", "गिर पड़ा", "गिर पड़ी", "गिर गए",
    "गिर गये", "फिसल गया", "फिसल गई", "फिसल गयी", "चोट", "चोट लगी", "खून", "लकवा", "सुन्न",
    "जल्दी आओ", "जल्दी बुलाओ", "अस्पताल चलो", "अस्पताल ले चलो", "हॉस्पिटल ले चलो", "डॉक्टर बुलाइए",
    "डॉक्टर को बुलाइए", "डॉक्टर को फोन", "फीवर", "चेस्ट पेन", "हार्ट अटैक", "ब्रीदिंग", "वोमिट",
    "वोमिटिंग",
    # added after the review (Appendix D2): the dot of the Hindi word for breath is sometimes lost, Latin letters
    "saas phool", "saas nahi aa",
    # added after the review (Appendix D2): the dot of the Hindi word for breath is sometimes lost, Devanagari
    "सास फूल", "सास नहीं आ",
    # added after the review (Appendix D3): a real spelling variant of बीमार, the vowel sign is different, Devanagari
    "बिमार",
    # added after the review: statements about not wanting to live (reviewer: alert the caregiver; what the system should SAY is a question for the mentor, not decided here), Latin letters
    "mar jaunga", "mar jaungi", "mar raha", "mar rahi", "marna chahta", "marna chahti",
    "jeena nahi",
    # added after the review: statements about not wanting to live (reviewer: alert the caregiver; what the system should SAY is a question for the mentor, not decided here), Devanagari
    "मर जाऊंगा", "मर जाऊंगी", "मर रहा", "मर रही", "मरना चाहता", "मरना चाहती", "जीना नहीं",
    # kept after 'chh' stopped being squeezed (revision 1c): 'andhera cha' was found before that, Latin letters
    "andhera cha",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   sans, ११२, १०८

# ---------------------------------------------------------------------------
# MEDICINE_WORDS - the words for "medicine". New list. It is used in three places:
#    - TAKEN_PHRASES (list 5): every medicine word followed by every ending ("goli li");
#    - EXTRA_DOSE_WORDS (list 13): a number before a medicine word ("paanch goli");
#    - by Stage 2, to tell a bare "le li" from a reply that names the medicine: the food and drink
#      words (list 15) block only the bare phrase, so "khane ke baad goli le li" is not blocked
#      when a medicine word stands in the same clause.
#    "tab" was removed (reviewer): in Hindi it means "then" ("tab maine li"). "tablet" stays.
#    The plural forms and "दवायी" were added by the reviewer.
# ---------------------------------------------------------------------------
MEDICINE_WORDS = (
    # Latin letters
    "dawai", "dawa", "davai", "dava", "dawayi", "davayi", "goli", "medicine", "medicines",
    "tablet", "tablets", "capsule", "pill", "pills", "syrup",
    # Devanagari
    "दवा", "दवाई", "गोली", "टेबलेट", "टैबलेट", "कैप्सूल", "मेडिसिन", "सिरप",
    # plural forms and one more spelling, added after the review
    "goliyan", "dawaiyan", "dawayein", "dawaen", "गोलियां", "दवाइयां", "दवाएं", "दवायी",
)


# ---------------------------------------------------------------------------
# 5. TAKEN_PHRASES
#    Clear statements that the medicine was taken. Be strict here (see the top). Everything with
#    a medicine word is built from MEDICINE_WORDS and TAKEN_ENDINGS below, in BOTH scripts, so a
#    recogniser that mixes scripts ("tablet ली", "गोली li") is understood too (reviewer, P2).
#    Left out on purpose: a bare "li" or "ली" (too short to trust); a bare "liya", "lia" or "लिया"
#    (it fits "maine khana kha liya", "I ate food", and any other thing taken); "kha li" and
#    "kha liya" on their own (same reason); "khayi" and "khaya" on their own (food); "khali"
#    (means "empty"); "pili" (means "yellow"); "ho gaya" ("dawai khatam ho gayi" means "the medicine
#    ran out"); "took" on its own ("it took a while"); and a bare "haan" (see AFFIRMATIVE_WORDS).
#    A bare "liya" is still a TAKE VERB (list 6): "nahi liya" is a clear "not taken".
#    Removed after the review: the medicine word "tab" (means "then"), the ending "pe li" (not a
#    standard form), and the English "took my", "taken my", "took them", "had taken" ("I took my
#    bath", "took them to the doctor", an earlier dose).
#    Doubtful but kept: "le li", "maine li", "maine liya" can also mean "bought / took something else"
#    ("chhutti le li"); the words for that are in OTHER_ACTIVITY_WORDS. "le lee" cleans to "le le"
#    (the command "take it"), which is correctly NOT in the list.
# ---------------------------------------------------------------------------
# What can follow a medicine word. ("pe li" was removed after the review. "khayi / khaya" and
# "kha chuka ..." were added: "goli khayi" is very common. They are endings, never phrases on
# their own, because on their own they would bring back "I ate food".)

TAKEN_ENDINGS = (
    # Latin letters
    "li", "liya", "lia", "kha li", "kha liya", "pi li", "pi liya", "kha chuka", "kha chuki",
    "kha chuke", "khayi", "khaya",
    # Devanagari
    "ली", "लिया", "खा ली", "खा लिया", "पी ली", "पी लिया", "खा चुका", "खा चुकी", "खाई", "खायी",
    "खाया",
)

TAKEN_PHRASES = (
    # Hindi, Latin letters
    "le li", "leli", "le liya", "le lia", "leliya", "lelia", "maine li", "maine liya", "maine lia",
    # English
    "took it", "took medicine", "took medicines", "took tablet", "took pill", "took pills",
    "took the medicine", "took the tablet", "took the pill", "took the pills", "have taken",
    "ive taken", "taken it", "already taken", "already took",
    # Hindi, Devanagari
    "ले ली", "लेली", "ले लिया", "लेलिया", "मैंने ली", "मैंने लिया",
    # added after the review: other spellings of 'maine', and 'I have already taken it', Latin letters
    "mene li", "mene liya", "mene lia", "main ne li", "main ne liya", "le chuka", "le chuki",
    "le chuke",
    # added after the review: other spellings of 'maine', and 'I have already taken it', Devanagari
    "मैने ली", "मैने लिया", "ले चुका", "ले चुकी", "ले चुके",
    # every medicine word followed by every ending, in both scripts (see MEDICINE_WORDS and TAKEN_ENDINGS)
    *_product(MEDICINE_WORDS, TAKEN_ENDINGS),
)


# ---------------------------------------------------------------------------
# 6. TAKE_VERBS
#    The words for "take". With a negation in the same clause ("nahi li") they make a clear
#    "NOT taken". Left out on purpose: "khayi / khaya" (could be about food), "liye" (means
#    "for"). Reviewer: keep as it is; adding a verb here can create a false "not taken".
# ---------------------------------------------------------------------------
TAKE_VERBS = (
    # Hindi, Latin letters
    "li", "liya", "lia", "le", "lena", "leni", "lene",
    # English
    "take", "took", "taken", "taking", "takes",
    # Hindi, Devanagari
    "ली", "लिया", "ले", "लेना", "लेनी", "लेने",
)


# ---------------------------------------------------------------------------
# 7. FORGOT_PHRASES
#    "I forgot" is a clear statement that the medicine was NOT taken.
#    Caution for Stage 2 (reviewer): "bhool gaya li ya nahi" means "I forgot whether I took it".
#    A forgot phrase together with a take verb, "ya nahi" or an unsure word must be "unclear".
# ---------------------------------------------------------------------------
FORGOT_PHRASES = (
    # Hindi, Latin letters and English
    "bhool gaya", "bhool gayi", "bhool gai", "bhul gaya", "bhul gayi", "bhul gai", "bhoolgaya",
    "bhoolgayi", "bhulgaya", "bhulgayi", "forgot",
    # Hindi, Devanagari
    "भूल गया", "भूल गई", "भूल गयी", "भुल गया", "भुल गई", "भुल गयी",
    # added after the review, Latin letters
    "bhool gaye", "bhul gaye", "bhoolgaye", "bhulgaye", "forgotten", "forget",
    # added after the review, Devanagari
    "भूल गए", "भूल गये", "भुल गए", "भुल गये",
)


# ---------------------------------------------------------------------------
# 8. NO_FILLERS
#    Small words that may stand next to a bare "no" without changing its meaning: "abhi nahi",
#    "ji nahi", "abhi tak nahi", "not yet". Any other word next to "nahi" makes the reply less
#    clear and it is asked again.
#    Removed after the review: "bhi" / "भी" ("dusri bhi nahi li" is about another medicine).
#    Added: only the spellings of "maine" (for "maine nahi li"). The reviewer also proposed main,
#    mai, ab, aaj, beta, beti: NOT applied ("main nahi" can mean "I am not"); see the report.
# ---------------------------------------------------------------------------
NO_FILLERS = (
    # Latin letters
    "ji", "jee", "abhi", "tak", "bilkul", "to", "toh", "yet", "please",
    # Devanagari
    "जी", "अभी", "तक", "बिल्कुल", "बिलकुल", "तो",
    # added after the review: the spellings of 'maine' (for 'maine nahi li'), Latin letters
    "maine", "mene",
    # added after the review: the spellings of 'maine' (for 'maine nahi li'), Devanagari
    "मैंने", "मैने",
)


# ---------------------------------------------------------------------------
# 9. REPEAT_PHRASES
#    "Say that again" or "I did not understand". Not an answer: the reminder is played again and
#    nothing is recorded as a report. "kya kaha" is NOT listed: it contains the question word
#    "kya". The other spellings of "nahi" ("samajh nhi aaya", the Devanagari "समझ नही आया") need no
#    entry: see SPELLING_VARIANTS. Stage 2 must check repeat requests BEFORE the extra-dose words
#    ("phir bolo" contains the extra-dose word "phir").
# ---------------------------------------------------------------------------
# Every opener followed by every speech verb: "dobara batao", "phir se bolo", "phir bolo" ...

_SPEECH_VERBS_LATIN = (
    # Latin letters
    "batao", "bolo", "sunao", "kaho", "bata do", "bol do", "suna do", "kah do", "bataiye",
    "boliye", "sunaiye",
)

_SPEECH_VERBS_DEVANAGARI = (
    # Devanagari
    "बताओ", "बोलो", "सुनाओ", "कहो", "बता दो", "बोल दो", "सुना दो", "बताइए", "बोलिए", "सुनाइए",
)

_REPEAT_OPENERS_LATIN = (
    # Latin letters ("phir" and "fir" added after the review)
    "dobara", "dubara", "phir se", "fir se", "ek baar", "phir", "fir",
)

_REPEAT_OPENERS_DEVANAGARI = (
    # Devanagari ("फिर" added after the review)
    "दोबारा", "दुबारा", "फिर से", "एक बार", "फिर",
)

REPEAT_PHRASES = (
    # Hindi, Latin letters
    "samajh nahi aaya", "samajh mein nahi aaya", "samajh nahi aayi", "samjh nahi aaya",
    "samjha nahi", "sunai nahi diya", "sunayi nahi diya", "sunai nahi de raha",
    "awaz nahi aa rahi",
    # English
    "repeat", "say again", "once more", "pardon",
    # Hindi, Devanagari
    "समझ नहीं आया", "समझ में नहीं आया", "समझ नहीं आई", "समझा नहीं", "सुनाई नहीं दिया",
    "आवाज नहीं आ रही", "रिपीट",
    # added after the review: other spellings of 'samajh nahi aaya', Latin letters
    "samaj nahi aaya", "samajh me nahi aaya", "samajh main nahi aaya",
    # added after the review: other spellings of 'samajh nahi aaya', Devanagari
    "समझ मे नही आया",
    # added after the review: feminine and continuous forms, Latin letters
    "sunai nahi de rahi", "sunayi nahi de rahi",
    # added after the review: feminine and continuous forms, Devanagari
    "सुनाई नहीं दे रहा", "सुनाई नहीं दे रही",
    # added after the review: 'louder' and 'slower', Latin letters
    "zor se bolo", "zor se boliye", "dheere bolo", "dheere boliye", "speak louder", "speak slowly",
    "louder", "slowly", "come again", "say that again",
    # added after the review: 'louder' and 'slower', Devanagari
    "जोर से बोलो", "जोर से बोलिए", "धीरे बोलो", "धीरे बोलिए",
    # every opener followed by every speech verb (within one script)
    *_product(_REPEAT_OPENERS_LATIN, _SPEECH_VERBS_LATIN),
    *_product(_REPEAT_OPENERS_DEVANAGARI, _SPEECH_VERBS_DEVANAGARI),
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   samajh nahin aaya, samajh nhi aaya, samjh nhi aaya, samaj nhi aaya, समझ नही आया, समझ नही आई,
#   सुनाई नही दिया, आवाज नही आ रही

# ---------------------------------------------------------------------------
# 10. AFFIRMATIVE_WORDS
#    "Yes", "OK", "fine". On their own they are NOT a report: "haan" can mean "yes, I hear you". A
#    reply made only of these words is asked again. ("hai" and "hain" are not really yes-words, but
#    harmless; the reviewer kept them.) "han" / "hanji" need no entry: they are the same words as
#    "haan" / "haanji" after cleaning.
# ---------------------------------------------------------------------------
AFFIRMATIVE_WORDS = (
    # Latin letters
    "haan", "ha", "haanji", "ji", "jee", "yes", "yeah", "yep", "yup", "yea", "ok", "okay", "theek",
    "thik", "hai", "hain", "accha", "achcha", "sahi", "sure", "bilkul", "alright",
    # Devanagari
    "हां", "हा", "हांजी", "जी", "ठीक", "है", "हैं", "अच्छा", "सही", "ओके", "यस",
    # added after the review, Devanagari
    "बिल्कुल", "बिलकुल", "श्योर", "येस",
    # kept after 'chh' stopped being squeezed (revision 1c): achha was found before that, Latin letters
    "achha",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   han, hanji

# ---------------------------------------------------------------------------
# 11. OTHER_TIME_WORDS
#    The reply names another time or day ("subah", "kal"). We cannot tell whether it is about THIS
#    dose, so it is asked again. Left out on purpose: "pehle" / "already" ("pehle hi le li" is a
#    common true answer). "tab" (then) is here since revision 1c, so "tab maine li" is not "taken";
#    a caregiver's abbreviation "BP tab le li" is therefore asked again. Removing a word here is NOT safe.
#    Stage 2 (reviewer): a time word that names this reminder's own slot should not block, and a
#    greeting ("good morning") should be stripped first.
# ---------------------------------------------------------------------------
OTHER_TIME_WORDS = (
    # Latin letters
    "kal", "parso", "parson", "subah", "subha", "dopahar", "dopehar", "dophar", "shaam", "raat",
    "yesterday", "tomorrow", "morning", "afternoon", "evening", "tonight", "night", "noon",
    # Devanagari
    "कल", "परसों", "सुबह", "दोपहर", "शाम", "रात",
    # added after the review, Latin letters
    "dupahar", "dupehar", "pichhle", "pichle", "pichhli", "pichli", "savere", "sawere",
    # added after the review, Devanagari
    "पिछले", "पिछली", "सवेरे",
    # added in revision 1c (project lead): 'tab' / 'तब' mean 'then', as in 'tab maine li', Latin letters
    "tab",
    # added in revision 1c (project lead): 'tab' / 'तब' mean 'then', as in 'tab maine li', Devanagari
    "तब",
)


# ---------------------------------------------------------------------------
# 12. FUTURE_PHRASES
#    "I will take it", "I take it every day": not a report of something already done.
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
FUTURE_PHRASES = (
    # Latin letters
    "lunga", "lungi", "loonga", "loongi", "lenge", "lete", "leta", "leti", "lena hai", "leni hai",
    "khaunga", "khaungi", "baad mein", "baadmein", "thodi der", "later", "will take", "ill take",
    "going to take", "about to take",
    # Devanagari
    "लूंगा", "लूंगी", "लेंगे", "लेता", "लेती", "लेना है", "लेनी है", "खाऊंगा", "खाऊंगी", "बाद में",
    "थोड़ी देर",
    # added after the review, Latin letters
    "lega", "legi", "khaonga", "khaongi", "baad me", "baadme", "lena chahiye", "leni chahiye",
    "roz", "rozana", "har roz", "daily", "every day", "everyday", "gonna take", "shall take",
    "will be taking", "will have",
    # added after the review, Devanagari
    "लुंगा", "लुंगी", "लेगा", "लेगी", "बाद मे", "लेना चाहिए", "लेनी चाहिए", "रोज", "रोजाना",
    "हर रोज",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   bad mein, bad me

# ---------------------------------------------------------------------------
# 13. EXTRA_DOSE_WORDS
#    "dobara le li" or "double" could mean a second dose. Dawai Saathi never advises about doses,
#    so such a reply is asked again and shown as unclear. The reviewer said KEEP. Quantity words
#    ("do goli"), half doses ("aadhi goli") and "ek aur goli" are included. Known cost: a prescription
#    of 2 tablets will always end "unclear" until the schedule has a quantity field.
#    MATCHED ON THE WHOLE REPLY (see WHOLE_REPLY_LISTS): "ek aur goli le li" must not be cut at "aur"
#    into "ek" and "goli le li".
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
# A number from 2 to 10 (or "both"). Used with MEDICINE_WORDS below (Appendix D4). The Latin
# spellings of the Hindi numbers are typical typings [native: please confirm]; a missing spelling
# only means a missed block, so add more if you know them. ("paanch" and "panch", "chaar" and
# "char", "saat" and "sat" are the same word after cleaning; so are "teen" and the English "ten".
# "पाँच" and "पांच" are the same word as well.) "chhe" and "che", "chhah" and "chah" are written
# both ways, because the cleaning keeps "chh" (revision 1c): a six typed without the second h is
# still a quantity.

NUMBER_WORDS = (
    # Hindi in Latin letters, and English
    "do", "teen", "chaar", "paanch", "chhe", "che", "chhah", "chah", "saat", "aath", "nau", "das",
    "dus", "dono", "two", "three", "four", "five", "six", "seven", "eight", "nine", "both",
    # digits 2 to 10
    "2", "3", "4", "5", "6", "7", "8", "9", "10",
    # Devanagari
    "दो", "तीन", "चार", "पाँच", "छह", "छः", "सात", "आठ", "नौ", "दस", "दोनों",
)

EXTRA_DOSE_WORDS = (
    # Latin letters
    "dobara", "dubara", "phir", "fir", "again", "twice", "double", "extra", "zyada", "jyada",
    "doosri", "dusri", "doosra", "dusra", "do baar",
    # Devanagari
    "दोबारा", "दुबारा", "फिर", "ज्यादा", "दूसरी", "दूसरा", "दो बार", "डबल", "एक्स्ट्रा",
    # added after the review: quantity ('do goli', '2 tablets': also built from NUMBER_WORDS below), Latin letters
    "two capsules",
    # added after the review: half a dose, one more. These contain 'aur' or 'ya', so this list is searched on the WHOLE reply (see WHOLE_REPLY_LISTS), Latin letters
    "aadhi", "aadha", "half", "thodi", "thoda", "ek aur", "aur ek", "aur le", "aur li",
    # added after the review: half a dose, one more. These contain 'aur' or 'ya', so this list is searched on the WHOLE reply (see WHOLE_REPLY_LISTS), Devanagari
    "आधी", "आधा", "थोड़ा", "थोड़ी",
    # added after the review: how many times, other spellings, Latin letters
    "baar baar", "kai baar", "teen baar", "dobar", "2 baar", "do dafa", "do dafe", "zada", "jada",
    "adhik", "dugna", "duguna", "dugni", "duguni", "doguna", "doguni", "teesri", "teesra",
    "doosre", "dusre",
    # added after the review: how many times, other spellings, Devanagari
    "दो दफा", "तीन बार", "बार बार", "जादा", "अधिक", "दुगना", "दुगनी", "दुगुना", "दुगुनी", "दोगुना",
    "दोगुनी", "तीसरी", "तीसरा", "दूसरे",
    # added after the review: a new or different medicine, Latin letters
    "nai", "nayi", "naya",
    # added after the review: a new or different medicine, Devanagari
    "नई", "नयी", "नया",
    # a number from 2 to 10 (or 'both') directly before a medicine word: 'paanch goli', '5 tablets' (Appendix D4)
    *_product(NUMBER_WORDS, MEDICINE_WORDS),
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   adhi, adha, bar bar, do bar, 2 bar
# Also approved, and produced by the building blocks below (so not written out again):
#   do goli, do goliyan, do tablet, do tablets, do dawai, do capsule, teen goli, teen tablet, dono
#   goli, dono goliyan, dono dawai, dono tablet, two tablets, two tablet, two pills, two pill, three
#   tablets, three pills, 2 goli, 2 tablet, 2 tablets, 2 pills, दो गोली, दो गोलियां, दो टेबलेट, दो
#   टैबलेट, दो दवाई, तीन गोली, तीन गोलियां, दोनों गोली, दोनों गोलियां, दोनों दवाई

# ---------------------------------------------------------------------------
# 14. QUALIFIERS
#    "BP wali", "sugar wala": the reply says WHICH medicine it is about. Stage 2 compares the word
#    before it with the words of the medicine being asked about, so a reply about another medicine
#    is not taken as a report for this one.
#    Added after the review: "ki / ka / ke / ke liye + medicine word" ("sugar ki goli"). CAUTION for
#    Stage 2: ki, ka and ke are everyday words ("khane ke baad"). They are qualifiers ONLY when a
#    medicine word follows them ("ke liye" counts as one marker).
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
QUALIFIERS = (
    # Latin letters
    "wali", "wala", "wale", "vali", "vala", "vale",
    # Devanagari
    "वाली", "वाला", "वाले",
    # added after the review: 'ki / ka / ke + medicine word' (see the note above), Latin letters
    "ki", "ka", "ke", "ke liye",
    # added after the review: 'ki / ka / ke + medicine word' (see the note above), Devanagari
    "की", "का", "के", "के लिए",
)


# ---------------------------------------------------------------------------
# 15. OTHER_ACTIVITY_WORDS
#    Food and drink, money, and other things people "take". "maine khana kha liya", "chai le li" and
#    "maine paise le li" (revision 1c) are not
#    about medicine, and "le li" must not turn them into "taken". The reviewer said KEEP, with one
#    refinement for Stage 2: the block applies to a BARE "le li" / "maine li" only. If a medicine
#    word (MEDICINE_WORDS) stands in the same clause ("khane ke baad goli le li"), the object is
#    explicit and the reply is accepted.
#    Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
OTHER_ACTIVITY_WORDS = (
    # Latin letters
    "khana", "khane", "roti", "chawal", "nashta", "nasta", "chai", "chay", "paani", "doodh",
    "dudh", "bhojan", "lunch", "dinner", "breakfast", "tea", "coffee", "water", "food", "meal",
    "milk", "ate", "eat", "eating", "drink", "drank",
    # Devanagari
    "खाना", "खाने", "रोटी", "चावल", "नाश्ता", "चाय", "पानी", "दूध", "भोजन",
    # added after the review: more food and drink, Latin letters
    "sabzi", "sabji", "dal", "dahi", "phal", "fal", "biscuit", "bread", "juice", "lassi",
    "paratha", "khichdi", "daliya", "paan", "bhaat", "rice", "fruit", "egg", "snack", "snacks",
    # added after the review: more food and drink, Devanagari
    "सब्जी", "दाल", "दही", "फल", "बिस्कुट", "ब्रेड", "जूस", "लस्सी", "पराठा", "खिचड़ी", "दलिया",
    "पान", "भात",
    # added after the review: other things people 'take' (buy, leave, advice), Latin letters
    "kharid", "kharida", "kharidi", "khareed", "chhutti", "chutti", "salah", "bought",
    # added after the review: other things people 'take' (buy, leave, advice), Devanagari
    "खरीद", "खरीदी", "खरीदा", "छुट्टी", "सलाह",
    # added in revision 1c (project lead): money, as in 'maine paise le li', Latin letters
    "paise", "paisa", "rupaye", "rupaya",
    # added in revision 1c (project lead): money, as in 'maine paise le li', Devanagari
    "पैसे", "पैसा", "रुपये", "रुपया",
)
# Also approved, but not written out above: after cleaning they are the same words as an entry above
# (a doubled letter, or another spelling of nahi). They are found all the same:
#   daal

# ---------------------------------------------------------------------------
# 16. UNSURE_WORDS (new)
#    Words that say the elder is not sure: "shayad le li" (maybe I took it), "mujhe lagta hai le li"
#    (I think I took it), "yaad nahi, li thi shayad". A reply with one of these can never be
#    "taken", and (Stage 2) not "not taken" either: "pata nahi li ya nahi" is unclear. This list is
#    SEPARATE from the negations on purpose. Reviewer's list 16: KEEP, add nothing more for now
#    ("pata" can also mean "address"; the cost of a wrong block is one re-ask).
#    Matched on the WHOLE reply (see WHOLE_REPLY_LISTS). Removing a word here is NOT safe.
# ---------------------------------------------------------------------------
UNSURE_WORDS = (
    # reviewer's list 16
    "shayad", "lagta", "lagti", "yaad", "pata", "malum", "maloom", "maybe", "perhaps", "probably",
    "think", "guess",
    # reviewer's list 16, Devanagari
    "शायद", "लगता", "लगती", "याद", "पता", "मालूम",
)


# ---------------------------------------------------------------------------
# 17. MISSED_PHRASES (new)
#    "The dose slipped away" without the word "forgot": "dawai chhoot gayi", "miss ho gayi".
#    Reviewer (list 7): count these as "not taken" ONLY when the same clause has a medicine word or a
#    qualifier ("BP wali chhoot gayi"); "chhoot gaya" alone can be about something else. That
#    condition cannot be written as a plain list, so these phrases have their own list for Stage 2.
#    No clash with "chot" (injury, in HELP_PHRASES) any more: the cleaning keeps the "chh" (revision
#    1c). Only these spellings are listed: "chut gaya" and "choot gaya" (no second h) are not found, and
#    "choot gaya" is read as "chot" and alerts. See the Stage 1 report.
# ---------------------------------------------------------------------------
MISSED_PHRASES = (
    # list 7 additions, Latin letters
    "chhoot gaya", "chhoot gayi", "chhoot gai", "chhoot gaye", "chhut gaya", "chhut gayi",
    "chhut gai", "chhut gaye", "miss ho gaya", "miss ho gayi", "miss ho gai", "missed", "skipped",
    # list 7 additions, Devanagari
    "छूट गया", "छूट गई", "छूट गयी", "छूट गए", "मिस हो गया", "मिस हो गई",
)


# ---------------------------------------------------------------------------
# 18. DESCRIPTOR_WORDS (new)
#    Describing a pill by colour or size ("peeli goli", "chhoti wali"). The system cannot match this
#    to the caregiver's names for the medicines, so such a reply must be "unclear", never "taken".
#    Reviewer's list 14, P2. ("pili" is yellow; "pi li" is "drank": the space matters.)
# ---------------------------------------------------------------------------
DESCRIPTOR_WORDS = (
    # list 14 additions, Latin letters
    "peeli", "peela", "pili", "safed", "lal", "lali", "hari", "hara", "neeli", "neela", "gulabi",
    "kali", "chhoti", "choti", "badi", "bada", "gol",
    # list 14 additions, Devanagari
    "पीली", "पीला", "सफेद", "लाल", "हरी", "हरा", "नीली", "नीला", "गुलाबी", "काली", "छोटी", "बड़ी",
    "बड़ा", "गोल",
)


# ---------------------------------------------------------------------------
# WHOLE_REPLY_LISTS - the lists that are matched on the WHOLE reply, joining words included,
#    instead of clause by clause. Why each one:
#      help        an alert must never be lost because a joining word cut a phrase
#      question    "ya nahi" ("... or not?") contains the joining word "ya"
#      unsure      uncertainty anywhere in the reply blocks the reply
#      extra_dose  "ek aur goli le li", "ek ya do goli": cutting at "aur" / "ya" would turn them into
#                  the harmless-looking "goli le li"
#    Only these lists may contain a joining word; intent.get_lexicon() refuses such an entry in any
#    other list. Every other list is matched clause by clause.
# ---------------------------------------------------------------------------
WHOLE_REPLY_LISTS = frozenset({"help", "question", "unsure", "extra_dose"})

# The lists by name. intent.get_lexicon() cleans each one; the names are also the field names
# of intent.CompiledLexicon.
CATEGORIES = {
    "conjunctions": CONJUNCTIONS,
    "negations": NEGATIONS,
    "question": QUESTION_PHRASES,
    "help": HELP_PHRASES,
    "taken": TAKEN_PHRASES,
    "take_verbs": TAKE_VERBS,
    "forgot": FORGOT_PHRASES,
    "no_fillers": NO_FILLERS,
    "repeat": REPEAT_PHRASES,
    "affirmative": AFFIRMATIVE_WORDS,
    "other_time": OTHER_TIME_WORDS,
    "future": FUTURE_PHRASES,
    "extra_dose": EXTRA_DOSE_WORDS,
    "qualifiers": QUALIFIERS,
    "other_activity": OTHER_ACTIVITY_WORDS,
    "unsure": UNSURE_WORDS,
    "missed": MISSED_PHRASES,
    "descriptors": DESCRIPTOR_WORDS,
    "medicine_words": MEDICINE_WORDS,
}
