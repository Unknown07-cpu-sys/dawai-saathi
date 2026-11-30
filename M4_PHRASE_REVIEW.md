# Dawai Saathi - Hindi and English word lists: review sheet

Milestone 4, Stage 1 (revision 1c). **Status: the reviewer's changes of 19 Nov 2026 (revision 1b) and the project lead's corrections of 23 Nov 2026 (revision 1c) are applied in `app/services/lexicon.py` and `app/services/intent.py`. This sheet is generated from the real `lexicon.py`, so the two always contain the same words. Reviewer sign-off: Approved by: ____________________ (name), date: ____________. Items tagged [native] in your sheet are still NOT confirmed by a native Hindi reader.**

## What changed in revision 1c (project lead's corrections of 23 Nov 2026)
- **"chh" is kept.** "chot" (injury) and "chhoot" (slipped away) are two different words again. A stretched "nahiii" is still "nahi".
- **Three false-"taken" gaps are closed:** `tab` / `तब` are other-time words; the money words (paise, paisa, rupaye, rupaya and the Devanagari forms) are other-activity words; a digit stuck to a letter is split ("2goli" = "2 goli").
- **Not changed:** the Devanagari "खा चुके" is NOT added; it waits for a Hindi reviewer (D4). The extra no-fillers are still out (D3). Extra-dose, food/drink and unsure lists are as approved. Marathi is not in. No fuzzy matching.
- **Retained spellings:** because "chh" is no longer squeezed, a few typings that used to be found by accident needed their own entries: `che goli` / `chah goli` (extra dose), `andhera cha` (help), `achha` (yes), `choti` (descriptor), `chutti` (food/other), `pichle` / `pichli` (other time). See D10.

### Exact entries added or removed since the 1b sheet (cleaned words compared)
- **4. Help / Danger / Feeling Unwell** (`help`): added `andhera cha`
- **10. Yes-Words** (`affirmative`): added `achha`
- **11. Other Time Words** (`other_time`): added `pichle`, `pichli`, `tab`, `तब`
- **13. Extra-Dose Words** (`extra_dose`): added 62 entries: the new number words `chah`, `che` each followed by every medicine word, in both scripts (for example `che dawai`, `che dawa`, `che davai`)
- **15. Food And Drink Words** (`other_activity`): added `chutti`, `paise`, `paisa`, `rupaye`, `rupaya`, `पैसे`, `पैसा`, `रुपये`, `रुपया`
- **18. Colour And Size Words** (`descriptors`): added `choti`

## What changed in revision 1b (reviewer's sheet of 19 Nov 2026)
- Every decision of your sheet (lists 1-15 and the new list 16) is applied. Entries that clean to the same words as another entry are not written out twice; section "Approved entries that are not written out" shows each one and the entry that covers it, and a test proves each is found.
- New: spelling variants of "nahi", the whole-reply view for four lists, digits, selective nukta, and the three new lists 17-19 (see below).
- Not applied, with reasons: D3 and D4 at the end of this sheet (D1 and D2 are resolved in 1c). **Nothing was invented to fill a gap.**

## Who should review, and how
- Someone who reads Hindi and uses it every day (Devanagari and Latin-letter typing). Marathi is **not** in these lists (see the last section).
- It takes about 20-30 minutes. For each list, look at what changed and then at the words.
- Write the answer back in plain words: *remove: ...*, *add: ...*, *keep as is*. You do not need to touch any code.
- **Which direction is safe depends on the list** (your correction is applied): see the table below. Removing a word from TAKEN is safe; removing a word from a list that *blocks* a "taken" can let a false "taken" through or miss an emergency. Adding to a blocker list is safe; **adding to TAKEN needs the most care.**

**Do not skip this:** Stage 2 (the rules that decide what a reply means) will not start until the Hindi lists are reviewed AND the Windows check of this stage is done.

## How matching works now (so you know what a spelling does)
- Capital letters, punctuation and doubled Latin letters do not matter ("Nahiii!" = "nahi", "haan" = "han"). **One exception (revision 1c): "chh" keeps its two h.** "chhoot", "chhhoot", "chhhhoot" all become "chhot"; a single "ch" stays "ch", so "chot" (injury) is not "chhoot" (slipped away) and "choti" is not "chhoti".
- **Digits next to letters (revision 1c):** a number and a letter typed together are two words: "2goli" = "2 goli", "5गोली" = "5 गोली", "500rupaye" = "500 rupaye". (Known cost: "108mg" is now "108 mg", and 108 is the ambulance number, so it raises a help alert.)
- **nahi spellings:** nahin, nahee, nhi, nhin, nehi become "nahi"; नही, नहिं, नहि become "नहीं", before any list is searched. The Latin and the Devanagari spellings are not mixed.
- **Dots:** the moon-dot "ँ" and the dot "ं" are the same, but a missing dot is NOT the same (सास is not साँस; कहा is not कहाँ). The dot under a letter (nukta) is ignored only for ज, फ, ख, ड, ढ (so धड़कन = धडकन), and kept for every other letter.
- **Digits:** Devanagari digits are read as digits (११२ = 112, ५ = 5).
- **Vowel signs** are never merged: ि and ी, ु and ू, अ and आ stay different (पीली is yellow, पी ली is drank).
- **Whole reply or one statement:** help, question, unsure and extra-dose are searched in the whole reply (joining words included). Every other list is searched statement by statement. Matching is exact and in order; there is no guessing.

## Safety reminder for reviewers
These lists only *match words*. They never diagnose, never advise, and never mark a medicine as verified. Anything the elder says is recorded as "Elder reported ...". When the system is not sure, it asks again; it never assumes "taken".

## Which direction is safe, per list

| # | List | Removing a word | Adding a word |
|---|------|-----------------|---------------|
| 1 | Conjunctions | usually safe | safe |
| 2 | Negations | **NOT safe** | safe |
| 3 | Question Words | **NOT safe** | safe |
| 4 | Help / Danger / Feeling Unwell | **NOT safe** (may miss an emergency) | safe (more alerts) |
| 5 | Taken | safe | **needs most care** |
| 6 | Take Verbs | safe | careful |
| 7 | Forgot | safe | careful |
| 8 | No-Fillers | safe | careful |
| 9 | Repeat Requests | safe | safe |
| 10 | Yes-Words | safe | safe |
| 11 | Other Time Words | **NOT safe** | safe |
| 12 | Future / Habit | **NOT safe** | safe |
| 13 | Extra-Dose Words | **NOT safe** | safe |
| 14 | Qualifiers | **NOT safe** | safe |
| 15 | Food And Drink Words | **NOT safe** | safe |
| 16 | Unsure Words | **NOT safe** | safe |
| 17 | Missed | safe | careful |
| 18 | Colour And Size Words | **NOT safe** | safe |
| 19 | Medicine Words | see lists 5 and 13 | see lists 5 and 13 |

Rows 16-19 are not in your table; I classified them with the same logic (the unsure and colour/size lists block a "taken"; the missed list can create "not taken"). Please confirm.

## Spelling variants (turned into the standard spelling before matching)
```
nahi  <-  nahin | nahee | nhi | nhin | nehi
नहीं  <-  नही | नहिं | नहि
```

## Sizes

| List | First draft | 1b | Now (1c) |
|------|-------------|----|----------|
| 1. Conjunctions (`conjunctions`) | 20 | 36 | 36 |
| 2. Negations (`negations`) | 22 | 29 | 29 |
| 3. Question Words (`question`) | 9 | 41 | 41 |
| 4. Help / Danger / Feeling Unwell (`help`) | 101 | 216 | 217 |
| 5. Taken (`taken`) | 210 | 756 | 756 |
| 6. Take Verbs (`take_verbs`) | 18 | 18 | 18 |
| 7. Forgot (`forgot`) | 17 | 27 | 27 |
| 8. No-Fillers (`no_fillers`) | 17 | 19 | 19 |
| 9. Repeat Requests (`repeat`) | 115 | 169 | 169 |
| 10. Yes-Words (`affirmative`) | 33 | 37 | 38 |
| 11. Other Time Words (`other_time`) | 24 | 33 | 37 |
| 12. Future / Habit (`future`) | 31 | 59 | 59 |
| 13. Extra-Dose Words (`extra_dose`) | 24 | 1349 | 1411 |
| 14. Qualifiers (`qualifiers`) | 9 | 17 | 17 |
| 15. Food And Drink Words (`other_activity`) | 35 | 80 | 89 |
| 16. Unsure Words (`unsure`) | new | 18 | 18 |
| 17. Missed (`missed`) | new | 19 | 19 |
| 18. Colour And Size Words (`descriptors`) | new | 30 | 31 |
| 19. Medicine Words (`medicine_words`) | new | 31 | 31 |

Total entries: first draft 685, 1b 2984, now 3062.

## 1. CONJUNCTIONS (joining words)
*36 entries after cleaning (`conjunctions`).*

A reply is cut into separate statements at these words (and at , ; : . ! ? and the danda). Each statement is judged alone, so "le li par nahi li" is read as two statements, not one.

**Changed after your review**
- The joining words from your list 1 are in (kyunki, isliye, jabki, halanki, balki, warna and the Devanagari forms).
- "aur" and "ya" still cut a reply, BUT the lists that need them inside a phrase (help, question, unsure, extra dose) are now matched on the WHOLE reply before it is cut (see "How matching works now").

Added - Latin letters (10):
```
pr | lekn | kyunki | kyuki | kyonki | isliye | jabki | halanki | balki | warna
```
Added - Devanagari (6):
```
क्योंकि | इसलिए | जबकि | हालांकि | बल्कि | वरना
```

*Size: 20 -> 36 entries.*

**Questions for the reviewer**
1. Is each word really a joining word an elder might say?

**All words of this list:**

Latin letters (21):
```
aur | par | lekin | magar | parantu | kintu | ya | but | and | or | however | pr | lekn |
kyunki | kyuki | kyonki | isliye | jabki | halanki | balki | warna
```
Devanagari (15):
```
और | पर | लेकिन | मगर | परंतु | परन्तु | किंतु | किन्तु | या | क्योंकि | इसलिए | जबकि |
हालांकि | बल्कि | वरना
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 2. NEGATIONS ("no", "not")
*29 entries after cleaning (`negations`).*

A reply with one of these can NEVER become "taken". "na", "न", "nai" and "mat" are left out on purpose (tag word "le li na?", "nai" = new, "mat" = an order).

**Changed after your review**
- The other spellings of "nahi" (nahin, nahee, nhi, nhin, nehi / नही, नहिं, नहि) are no longer separate entries. They are turned into the standard "nahi" / "नहीं" BEFORE matching, so "nhi le li" and "samajh nhi aaya" work in every list (see "Spelling variants").

Added - Latin letters (12):
```
isnt | arent | hadnt | wouldnt | couldnt | shouldnt | neither | nor | none | nothing |
without | bina
```
Added - Devanagari (1):
```
बिना
```

*Size: 22 -> 29 entries.*

**Questions for the reviewer**
1. Are all of these really "no / not"?
2. Which spellings of "nahi" do elders or caregivers actually type that are still missing?

**All words of this list:**

Latin letters (27):
```
nahi | no | not | never | nope | nah | didnt | havent | hasnt | dont | doesnt | wasnt |
wont | cant | cannot | isnt | arent | hadnt | wouldnt | couldnt | shouldnt | neither |
nor | none | nothing | without | bina
```
Devanagari (2):
```
नहीं | बिना
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 3. QUESTION WORDS
*41 entries after cleaning (`question`).*

The reply is a question, not a report: "Maine BP wali goli li kya?" is never recorded as "taken". (A question mark is also detected separately.) Matched on the WHOLE reply because "ya nahi" contains a joining word.

**Changed after your review**
- Your additions are in: kaun, kab, kyun, kaise, kahan, kitni, kisne, "ya nahi", English question words and the Devanagari forms.
- "कहाँ / कहां" (where) is a question word; "कहा" (said) is NOT (the two are kept apart on purpose).

Added - Latin letters (18):
```
kaun | kaunsi | kaunsa | kab | kyun | kyon | kyu | kaise | kahan | kitni | kitne | kisne |
ya nahi | what | when | why | who | which
```
Added - Devanagari (14):
```
कौन | कौनसी | कौनसा | कौन सी | कौन सा | कब | क्यों | क्यूं | कैसे | कहां | कितनी | कितने |
किसने | या नहीं
```

*Size: 9 -> 41 entries.*

**Questions for the reviewer**
1. Are there other question words an elder would use that should also stop a reply from counting as a report?

**All words of this list:**

Latin letters (26):
```
kya | did i | have i | do i | am i | was i | can i | should i | kaun | kaunsi | kaunsa |
kab | kyun | kyon | kyu | kaise | kahan | kitni | kitne | kisne | ya nahi | what | when |
why | who | which
```
Devanagari (15):
```
क्या | कौन | कौनसी | कौनसा | कौन सी | कौन सा | कब | क्यों | क्यूं | कैसे | कहां | कितनी |
कितने | किसने | या नहीं
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 4. HELP / DANGER / FEELING UNWELL
*217 entries after cleaning (`help`).*

HIGHEST priority. If a reply contains any of these the caregiver is alerted, even if the reply also says "le li" and even if the word is negated ("madad nahi chahiye"). We deliberately over-alert. Dawai Saathi does NOT diagnose and gives no medical advice. Matched on the WHOLE reply.

**Changed after your review**
- A bare "सास / saas" is NOT a help word (it means mother-in-law). "साँस / सांस" (breath) is. The phrases "सास फूल", "सास नहीं आ" and the Latin "saas phool", "saas nahi aa" are in, for the case where the dot is missing.
- The emergency numbers 112 and 108 work in Devanagari digits too (११२, १०८): digits are read as digits before matching.
- "धड़कन" and "धडकन" (with and without the dot under ड) are the same word.
- Both spellings of "बीमार / बिमार" are in.
- **Revision 1c:** `chot` and `chot lagi` are still here (injury). "chhoot gayi" (slipped away) is no longer confused with them. `andhera cha` ("andhera chha" with the single h) is written out because "chha" is no longer squeezed into "cha".
- Statements about not wanting to live ("mar jaunga", "jeena nahi" ...) are in, as the sheet says: alert the caregiver. **What the system SAYS back is a mentor decision and is NOT decided here.**
- Not added (as the sheet says): a bare "saas", "sunn", a bare "gira" / "giri", "ill", "doctor", "kam".

Added - Latin letters (66):
```
takleef | taklif | bechaini | bechain | behoshi | beemar | ghabrata | ghabrati | michla |
michlana | jee michla | dam ghut | dum ghut | thanda pasina | sir ghoom | sar ghoom |
sir ghum | sar ghum | andhera chha | aankhon ke aage andhera | kamzor lag raha |
kamzor lag rahi | kamjori | gir pada | gir padi | gir gaye | main gira | main giri |
fisal gaya | fisal gayi | phisal gaya | phisal gayi | slip ho gaya | slip gaya |
slip gayi | slipped | chot | chot lagi | khoon | khun | lakwa | jaldi aao | jaldi bulao |
aspatal chalo | aspatal le chalo | doctor bulaiye | doctor ko bulaiye | doctor ko phone |
im ill | i am ill | feel ill | feeling ill | fell off | fell over | fell from | fell in |
saas phool | saas nahi aa | mar jaunga | mar jaungi | mar raha | mar rahi | marna chahta |
marna chahti | jeena nahi | andhera cha
```
Added - Devanagari (50):
```
तकलीफ | बेचैनी | बेहोशी | घबराता | घबराती | मिचला | मिचलाना | जी मिचला | दम घुट |
ठंडा पसीना | सिर घूम | सर घूम | अंधेरा छा | कमजोर लग | गिर पड़ा | गिर पड़ी | गिर गए |
गिर गये | फिसल गया | फिसल गई | फिसल गयी | चोट | चोट लगी | खून | लकवा | सुन्न | जल्दी आओ |
जल्दी बुलाओ | अस्पताल चलो | अस्पताल ले चलो | हॉस्पिटल ले चलो | डॉक्टर बुलाइए |
डॉक्टर को बुलाइए | डॉक्टर को फोन | फीवर | चेस्ट पेन | हार्ट अटैक | ब्रीदिंग | वोमिट |
वोमिटिंग | सास फूल | सास नहीं आ | बिमार | मर जाऊंगा | मर जाऊंगी | मर रहा | मर रही |
मरना चाहता | मरना चाहती | जीना नहीं
```

*Size: 101 -> 217 entries.*

**Questions for the reviewer**
1. Is each word a sign the elder needs a person (pain, dizziness, breathing, falling, emergency)?
2. Which words are still missing?

**All words of this list:**

Latin letters (135):
```
bachao | bachaiye | madad | madat | sahayata | chakkar | dard | bukhar | ulti |
ghabrahat | ghabra | behosh | bimar | kamzori | saans | dhadkan | seene | seena |
tabiyat | tabiat | tabyat | gir gaya | gir gayi | gir gai | girgaya | girgayi |
doctor bulao | doctor ko bulao | doctor chahiye | hospital chalo | hospital le chalo |
theek nahi | thik nahi | 112 | 108 | help | sos | emergency | ambulance | unwell | sick |
dizzy | dizziness | faint | fainting | fainted | vomit | vomiting | nausea | nauseous |
fever | breathless | breathe | breathing | bleeding | fallen | fell down | pain | uneasy |
weakness | feel weak | feeling weak | not well | not feeling well | dont feel well |
not feel well | feeling bad | feel bad | heart attack | takleef | taklif | bechaini |
bechain | behoshi | beemar | ghabrata | ghabrati | michla | michlana | jee michla |
dam ghut | dum ghut | thanda pasina | sir ghoom | sar ghoom | sir ghum | sar ghum |
andhera chha | aankhon ke aage andhera | kamzor lag raha | kamzor lag rahi | kamjori |
gir pada | gir padi | gir gaye | main gira | main giri | fisal gaya | fisal gayi |
phisal gaya | phisal gayi | slip ho gaya | slip gaya | slip gayi | slipped | chot |
chot lagi | khoon | khun | lakwa | jaldi aao | jaldi bulao | aspatal chalo |
aspatal le chalo | doctor bulaiye | doctor ko bulaiye | doctor ko phone | im ill |
i am ill | feel ill | feeling ill | fell off | fell over | fell from | fell in |
saas phool | saas nahi aa | mar jaunga | mar jaungi | mar raha | mar rahi | marna chahta |
marna chahti | jeena nahi | andhera cha
```
Devanagari (82):
```
बचाओ | बचाइए | मदद | सहायता | हेल्प | इमरजेंसी | एमरजेंसी | एम्बुलेंस | एंबुलेंस | चक्कर |
दर्द | बुखार | उल्टी | घबराहट | घबरा | बेहोश | बीमार | कमजोरी | सांस | धड़कन | सीने |
सीना | तबीयत | तबियत | गिर गया | गिर गई | गिर गयी | डॉक्टर बुलाओ | डॉक्टर को बुलाओ |
डॉक्टर चाहिए | हॉस्पिटल चलो | ठीक नहीं | तकलीफ | बेचैनी | बेहोशी | घबराता | घबराती |
मिचला | मिचलाना | जी मिचला | दम घुट | ठंडा पसीना | सिर घूम | सर घूम | अंधेरा छा |
कमजोर लग | गिर पड़ा | गिर पड़ी | गिर गए | गिर गये | फिसल गया | फिसल गई | फिसल गयी | चोट |
चोट लगी | खून | लकवा | सुन्न | जल्दी आओ | जल्दी बुलाओ | अस्पताल चलो | अस्पताल ले चलो |
हॉस्पिटल ले चलो | डॉक्टर बुलाइए | डॉक्टर को बुलाइए | डॉक्टर को फोन | फीवर | चेस्ट पेन |
हार्ट अटैक | ब्रीदिंग | वोमिट | वोमिटिंग | सास फूल | सास नहीं आ | बिमार | मर जाऊंगा |
मर जाऊंगी | मर रहा | मर रही | मरना चाहता | मरना चाहती | जीना नहीं
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 5. TAKEN - clear statements that the medicine WAS taken
*756 entries after cleaning (`taken`).*

THE MOST IMPORTANT LIST. A word may be here only if it can ONLY mean "I took my medicine". The "medicine word + ending" forms are built from the two small lists shown below, in both scripts, so "tablet ली" and "गोली li" work too.

Left out on purpose: a lone "li" / "ली"; a lone "liya" / "lia" / "लिया" ("maine khana kha liya"); "kha li", "kha liya", "khayi", "khaya" on their own (food); "khali" (empty); "pili" (yellow); "ho gaya"; "took" on its own; a bare "haan".

**Changed after your review**
- **Revision 1c: unchanged on purpose.** The Devanagari ending "खा चुके" is NOT added: it waits for a Hindi reviewer (see D4). The Latin "kha chuke", "खा चुका", "खा चुकी" and "ले चुके" are unchanged.
- **Removed:** the medicine word `tab` (means "then"), the ending `pe li`, and the English `took my`, `taken my`, `took them`, `had taken`.
- **Added:** the endings kha chuka / kha chuki / kha chuke / khayi / khaya (and Devanagari); the plurals goliyan, dawaiyan, dawayein, dawaen (and Devanagari); the spelling दवायी; mene / main ne / मैने; le chuka / le chuki / le chuke; every medicine word with every ending across both scripts.
- **Not decided here:** whether the food/drink rule blocks "le li" (Stage 2). The rule recorded in lexicon.py: it applies only when there is NO medicine word in the same statement, so "khane ke baad goli le li" still works and "chai le li" does not.

Added to the medicine words - Latin letters (4):
```
goliyan | dawaiyan | dawayein | dawaen
```
Added to the medicine words - Devanagari (4):
```
गोलियां | दवाइयां | दवाएं | दवायी
```

Removed from the medicine words: `tab`

Added to the endings - Latin letters (5):
```
kha chuka | kha chuki | kha chuke | khayi | khaya
```
Added to the endings - Devanagari (5):
```
खा चुका | खा चुकी | खाई | खायी | खाया
```

Removed from the endings: `pe li`

Added (written out) - Latin letters (8):
```
mene li | mene liya | mene lia | main ne li | main ne liya | le chuka | le chuki |
le chuke
```
Added (written out) - Devanagari (5):
```
मैने ली | मैने लिया | ले चुका | ले चुकी | ले चुके
```

Removed (written out): `took my`, `took them`, `had taken`, `taken my`

*Size: 210 -> 756 entries after the combinations.*

**Questions for the reviewer**
1. Could an elder say ANY of these about something that is not their medicine? Mark every doubtful entry for removal. (Removing from this list is safe.)
2. Which natural ways of saying "I took it" are still missing?

**All words of this list:**

Written out in full - Latin letters (32):
```
le li | leli | le liya | le lia | leliya | lelia | maine li | maine liya | maine lia |
took it | took medicine | took medicines | took tablet | took pill | took pills |
took the medicine | took the tablet | took the pill | took the pills | have taken |
ive taken | taken it | already taken | already took | mene li | mene liya | mene lia |
main ne li | main ne liya | le chuka | le chuki | le chuke
```
Written out in full - Devanagari (11):
```
ले ली | लेली | ले लिया | लेलिया | मैंने ली | मैंने लिया | मैने ली | मैने लिया | ले चुका |
ले चुकी | ले चुके
```

**Built by combining two small lists** (713 entries are made this way, so you only need to check the parts):

Medicine words (31):
```
dawai | dawa | davai | dava | dawayi | davayi | goli | medicine | medicines | tablet |
tablets | capsule | pill | pills | syrup | दवा | दवाई | गोली | टेबलेट | टैबलेट | कैप्सूल |
मेडिसिन | सिरप | goliyan | dawaiyan | dawayein | dawaen | गोलियां | दवाइयां | दवाएं |
दवायी
```

Endings (every medicine word is followed by every ending, in BOTH scripts, mixed scripts too) (23):
```
li | liya | lia | kha li | kha liya | pi li | pi liya | kha chuka | kha chuki |
kha chuke | khayi | khaya | ली | लिया | खा ली | खा लिया | पी ली | पी लिया | खा चुका |
खा चुकी | खाई | खायी | खाया
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 6. TAKE VERBS
*18 entries after cleaning (`take_verbs`).*

The verbs for "take". With a negation in the same statement ("nahi li") they make a clear "NOT taken". Left out: "khayi", "khaya" (could be food) and "liye" (means "for").

**Changed after your review**
- No change (as the sheet says: keep as is).

No word added or removed.

*Size: 18 -> 18 entries.*

**Questions for the reviewer**
1. Are all of these forms of "to take"?

**All words of this list:**

Latin letters (12):
```
li | liya | lia | le | lena | leni | lene | take | took | taken | taking | takes
```
Devanagari (6):
```
ली | लिया | ले | लेना | लेनी | लेने
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 7. FORGOT
*27 entries after cleaning (`forgot`).*

"I forgot" is a clear statement that the medicine was NOT taken.

**Changed after your review**
- Your additions are in: bhool gaye / bhul gaye (spaced and joined), forgotten, forget, and the Devanagari forms भूल गए / भूल गये / भुल गए / भुल गये.
- The "chhoot gayi" family is a SEPARATE list (17): it counts only with a medicine word or qualifier.

Added - Latin letters (6):
```
bhool gaye | bhul gaye | bhoolgaye | bhulgaye | forgotten | forget
```
Added - Devanagari (4):
```
भूल गए | भूल गये | भुल गए | भुल गये
```

*Size: 17 -> 27 entries.*

**Questions for the reviewer**
1. Are these all natural ways to say "I forgot"?

**All words of this list:**

Latin letters (17):
```
bhool gaya | bhool gayi | bhool gai | bhul gaya | bhul gayi | bhul gai | bhoolgaya |
bhoolgayi | bhulgaya | bhulgayi | forgot | bhool gaye | bhul gaye | bhoolgaye | bhulgaye |
forgotten | forget
```
Devanagari (10):
```
भूल गया | भूल गई | भूल गयी | भुल गया | भुल गई | भुल गयी | भूल गए | भूल गये | भुल गए |
भुल गये
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 8. NO-FILLERS (small words allowed next to "nahi")
*19 entries after cleaning (`no_fillers`).*

"abhi nahi", "ji nahi", "abhi tak nahi", "not yet" still count as a clear "not taken". Any other word next to "nahi" makes the reply less clear, and it is asked again.

**Changed after your review**
- **Removed:** `bhi` and `भी` ("dusri bhi nahi li" is about a different medicine).
- **Added:** `maine`, `mene`, `मैंने`, `मैने` (so "maine nahi li" is a clear "not taken").
- **NOT applied (decision needed, see D3; unchanged in revision 1c):** main, mai, ab, aaj, beta, beti, मैं, अब, आज, बेटा, बेटी. The sheet itself says to test first; "main nahi" can mean "I am not", and a false "not taken" could lead to a second dose.

Added - Latin letters (2):
```
maine | mene
```
Added - Devanagari (2):
```
मैंने | मैने
```

Removed: `bhi`, `भी`

*Size: 17 -> 19 entries.*

**Questions for the reviewer**
1. Do these small words really leave the meaning of "nahi" unchanged?

**All words of this list:**

Latin letters (11):
```
ji | jee | abhi | tak | bilkul | to | toh | yet | please | maine | mene
```
Devanagari (8):
```
जी | अभी | तक | बिल्कुल | बिलकुल | तो | मैंने | मैने
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 9. REPEAT REQUESTS ("say that again" / "I did not understand")
*169 entries after cleaning (`repeat`).*

Not an answer: the reminder is played again and nothing is recorded as a report. "kya kaha" is NOT listed because it contains the question word "kya". **Stage 2 must check these BEFORE the extra-dose words** ("phir bolo" contains "phir").

**Changed after your review**
- Added: other spellings of "samajh nahi aaya", feminine / continuous forms of "sunai nahi diya", "louder / slower" requests, and the openers phir / fir / फिर.

Added to the openers - Latin letters (2):
```
phir | fir
```
Added to the openers - Devanagari (1):
```
फिर
```

Added (written out) - Latin letters (15):
```
samaj nahi aaya | samajh me nahi aaya | samajh main nahi aaya | sunai nahi de rahi |
sunayi nahi de rahi | zor se bolo | zor se boliye | dheere bolo | dheere boliye |
speak louder | speak slowly | louder | slowly | come again | say that again
```
Added (written out) - Devanagari (7):
```
समझ मे नही आया | सुनाई नहीं दे रहा | सुनाई नहीं दे रही | जोर से बोलो | जोर से बोलिए |
धीरे बोलो | धीरे बोलिए
```

*Size: 115 -> 169 entries after the combinations.*

**Questions for the reviewer**
1. Are all of these natural ways to ask for a repeat?

**All words of this list:**

Written out in full - Latin letters (28):
```
samajh nahi aaya | samajh mein nahi aaya | samajh nahi aayi | samjh nahi aaya |
samjha nahi | sunai nahi diya | sunayi nahi diya | sunai nahi de raha |
awaz nahi aa rahi | repeat | say again | once more | pardon | samaj nahi aaya |
samajh me nahi aaya | samajh main nahi aaya | sunai nahi de rahi | sunayi nahi de rahi |
zor se bolo | zor se boliye | dheere bolo | dheere boliye | speak louder | speak slowly |
louder | slowly | come again | say that again
```
Written out in full - Devanagari (14):
```
समझ नहीं आया | समझ में नहीं आया | समझ नहीं आई | समझा नहीं | सुनाई नहीं दिया |
आवाज नहीं आ रही | रिपीट | समझ मे नही आया | सुनाई नहीं दे रहा | सुनाई नहीं दे रही |
जोर से बोलो | जोर से बोलिए | धीरे बोलो | धीरे बोलिए
```

**Built by combining two small lists** (127 entries are made this way, so you only need to check the parts):

Openers (12):
```
dobara | dubara | phir se | fir se | ek baar | phir | fir | दोबारा | दुबारा | फिर से |
एक बार | फिर
```

Speech verbs (every opener is followed by every verb, within one script) (21):
```
batao | bolo | sunao | kaho | bata do | bol do | suna do | kah do | bataiye | boliye |
sunaiye | बताओ | बोलो | सुनाओ | कहो | बता दो | बोल दो | सुना दो | बताइए | बोलिए | सुनाइए
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 10. YES-WORDS
*38 entries after cleaning (`affirmative`).*

"haan", "ji", "ok"... On their own these are NOT a report ("haan" can mean "yes, I can hear you"). A reply made only of these words is asked again.

**Changed after your review**
- **Revision 1c:** `achha` is written out (before, "achha" was squeezed into "acha"; with "chh" kept it needs its own entry). Nothing else changed.

Added - Latin letters (1):
```
achha
```
Added - Devanagari (4):
```
बिल्कुल | बिलकुल | श्योर | येस
```

*Size: 33 -> 38 entries.*

**Questions for the reviewer**
1. Are all of these "yes / fine" words?

**All words of this list:**

Latin letters (23):
```
haan | ha | haanji | ji | jee | yes | yeah | yep | yup | yea | ok | okay | theek | thik |
hai | hain | accha | achcha | sahi | sure | bilkul | alright | achha
```
Devanagari (15):
```
हां | हा | हांजी | जी | ठीक | है | हैं | अच्छा | सही | ओके | यस | बिल्कुल | बिलकुल |
श्योर | येस
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 11. OTHER TIME WORDS
*37 entries after cleaning (`other_time`).*

The reply names another time or day ("subah", "kal"). We cannot tell whether it is about THIS dose, so it is asked again. "pehle" and "already" are left out: "pehle hi le li" is a common true answer.

**Changed after your review**
- Your additions are in: dupahar, pichhle / pichle, pichhli / pichli, savere and the Devanagari forms.
- **Revision 1c (project lead): `tab` and `तब` ("then") are in**, so "tab maine li" (then I took it) is no longer a clean "taken". Only the exact word counts: "tablet", "tabiyat", "तबीयत" are not found as other time.
- **Known cost:** "BP ki goli tab le li" is also found as other time, so Stage 2 will ask again (the safe direction).

Added - Latin letters (9):
```
dupahar | dupehar | pichhle | pichle | pichhli | pichli | savere | sawere | tab
```
Added - Devanagari (4):
```
पिछले | पिछली | सवेरे | तब
```

*Size: 24 -> 37 entries.*

**Questions for the reviewer**
1. Are all of these times / days?

**All words of this list:**

Latin letters (27):
```
kal | parso | parson | subah | subha | dopahar | dopehar | dophar | shaam | raat |
yesterday | tomorrow | morning | afternoon | evening | tonight | night | noon | dupahar |
dupehar | pichhle | pichle | pichhli | pichli | savere | sawere | tab
```
Devanagari (10):
```
कल | परसों | सुबह | दोपहर | शाम | रात | पिछले | पिछली | सवेरे | तब
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 12. FUTURE / HABIT
*59 entries after cleaning (`future`).*

"I will take it", "I take it every day": not a report of something already done, so it is asked again.

**Changed after your review**
- Your additions are in (lega / legi, khaonga, baad me, lena chahiye, roz / rozana, English future forms, Devanagari).

Added - Latin letters (18):
```
lega | legi | khaonga | khaongi | baad me | baadme | lena chahiye | leni chahiye | roz |
rozana | har roz | daily | every day | everyday | gonna take | shall take |
will be taking | will have
```
Added - Devanagari (10):
```
लुंगा | लुंगी | लेगा | लेगी | बाद मे | लेना चाहिए | लेनी चाहिए | रोज | रोजाना | हर रोज
```

*Size: 31 -> 59 entries.*

**Questions for the reviewer**
1. Are these all future or habit forms?

**All words of this list:**

Latin letters (38):
```
lunga | lungi | loonga | loongi | lenge | lete | leta | leti | lena hai | leni hai |
khaunga | khaungi | baad mein | baadmein | thodi der | later | will take | ill take |
going to take | about to take | lega | legi | khaonga | khaongi | baad me | baadme |
lena chahiye | leni chahiye | roz | rozana | har roz | daily | every day | everyday |
gonna take | shall take | will be taking | will have
```
Devanagari (21):
```
लूंगा | लूंगी | लेंगे | लेता | लेती | लेना है | लेनी है | खाऊंगा | खाऊंगी | बाद में |
थोड़ी देर | लुंगा | लुंगी | लेगा | लेगी | बाद मे | लेना चाहिए | लेनी चाहिए | रोज |
रोजाना | हर रोज
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 13. EXTRA-DOSE WORDS
*1411 entries after cleaning (`extra_dose`).*

"dobara le li", "double", "do goli", "aadhi goli", "ek aur goli" could mean a second dose or a part dose. Dawai Saathi never gives dose advice, so such a reply is asked again and shown as unclear. **Matched on the WHOLE reply**, because "ek aur" and "ek ya do" contain a joining word that would otherwise cut the phrase in two.

**Changed after your review**
- Kept (your decision: KEEP).
- **Revision 1c:** a digit typed against a letter is split first, so "2goli" is found like "2 goli" and "5गोली" like "5 गोली". The number words `che` and `chah` are new (spellings of 6 that used to be squeezed into `ce` and `cah`).
- Added: half doses (aadhi, aadha, half, thodi, thoda), "ek aur / aur ek / aur le / aur li", "baar baar", dugna / duguna / doguna, teesri / doosre, nai / nayi / naya, and every number word 2-10 (and "both", "dono") before every medicine word, in both scripts ("पाँच गोली", "5 goli", "५ गोली").
- A single "1 goli" / "ek goli" is NOT in the list.

Added (written out) - Latin letters (33):
```
two capsules | aadhi | aadha | half | thodi | thoda | ek aur | aur ek | aur le | aur li |
baar baar | kai baar | teen baar | dobar | 2 baar | do dafa | do dafe | zada | jada |
adhik | dugna | duguna | dugni | duguni | doguna | doguni | teesri | teesra | doosre |
dusre | nai | nayi | naya
```
Added (written out) - Devanagari (21):
```
आधी | आधा | थोड़ा | थोड़ी | दो दफा | तीन बार | बार बार | जादा | अधिक | दुगना | दुगनी |
दुगुना | दुगुनी | दोगुना | दोगुनी | तीसरी | तीसरा | दूसरे | नई | नयी | नया
```

*Size: 24 -> 1411 entries after the combinations.*

**Questions for the reviewer**
1. Which words are missing or wrong?

**All words of this list:**

Written out in full - Latin letters (48):
```
dobara | dubara | phir | fir | again | twice | double | extra | zyada | jyada | doosri |
dusri | doosra | dusra | do baar | two capsules | aadhi | aadha | half | thodi | thoda |
ek aur | aur ek | aur le | aur li | baar baar | kai baar | teen baar | dobar | 2 baar |
do dafa | do dafe | zada | jada | adhik | dugna | duguna | dugni | duguni | doguna |
doguni | teesri | teesra | doosre | dusre | nai | nayi | naya
```
Written out in full - Devanagari (30):
```
दोबारा | दुबारा | फिर | ज्यादा | दूसरी | दूसरा | दो बार | डबल | एक्स्ट्रा | आधी | आधा |
थोड़ा | थोड़ी | दो दफा | तीन बार | बार बार | जादा | अधिक | दुगना | दुगनी | दुगुना |
दुगुनी | दोगुना | दोगुनी | तीसरी | तीसरा | दूसरे | नई | नयी | नया
```

**Built by combining two small lists** (1333 entries are made this way, so you only need to check the parts):

Number words 2 to 10 and 'both' (each one is followed by every medicine word, in BOTH scripts) (43):
```
do | teen | chaar | paanch | chhe | che | chhah | chah | saat | aath | nau | das | dus |
dono | two | three | four | five | six | seven | eight | nine | both | 2 | 3 | 4 | 5 | 6 |
7 | 8 | 9 | 10 | दो | तीन | चार | पाँच | छह | छः | सात | आठ | नौ | दस | दोनों
```

Medicine words (the same list as in list 5) (31):
```
dawai | dawa | davai | dava | dawayi | davayi | goli | medicine | medicines | tablet |
tablets | capsule | pill | pills | syrup | दवा | दवाई | गोली | टेबलेट | टैबलेट | कैप्सूल |
मेडिसिन | सिरप | goliyan | dawaiyan | dawayein | dawaen | गोलियां | दवाइयां | दवाएं |
दवायी
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 14. QUALIFIERS ("BP wali", "sugar wala")
*17 entries after cleaning (`qualifiers`).*

The reply says WHICH medicine it is about. Stage 2 compares the word before it with the medicine being asked about, so a reply about a different medicine is not accepted for this one.

**Changed after your review**
- Added: ki / ka / ke / ke liye and की / का / के / के लिए. **These are everyday words** ("khane ke baad"). They must count as a qualifier ONLY when a medicine word follows them (Stage 2 rule, stated at the top of the list).

Added - Latin letters (4):
```
ki | ka | ke | ke liye
```
Added - Devanagari (4):
```
की | का | के | के लिए
```

*Size: 9 -> 17 entries.*

**Questions for the reviewer**
1. Are these all the "wala / wali / wale / ki / ka / ke" forms?

**All words of this list:**

Latin letters (10):
```
wali | wala | wale | vali | vala | vale | ki | ka | ke | ke liye
```
Devanagari (7):
```
वाली | वाला | वाले | की | का | के | के लिए
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 15. FOOD AND DRINK WORDS
*89 entries after cleaning (`other_activity`).*

"maine khana kha liya" and "chai le li" are not about medicine. If one of these words is in the reply and the same statement has NO medicine word, a bare "le li" is NOT accepted. ("khane ke baad goli le li" names the medicine, so it is not blocked.)

**Changed after your review**
- Your additions are in (sabzi, dal, dahi, phal, biscuit, bread, juice, lassi, paratha, khichdi, daliya, paan, bhaat, fruit, egg, snack, kharid..., chhutti, chutti, salah, bought and the Devanagari forms).
- **Revision 1c (project lead): the money words `paise, paisa, rupaye, rupaya, पैसे, पैसा, रुपये, रुपया` are in**, so "maine paise le li" is no longer a clean "taken". "paise ki goli le li" still names a medicine word in the same statement (Stage 2 rule).
- `chutti` is now written out (it used to be covered by `chhutti` through the doubled-letter rule). With "chh" kept, "chhutti" and "chutti" are two spellings and both are listed.

Added - Latin letters (32):
```
sabzi | sabji | dal | dahi | phal | fal | biscuit | bread | juice | lassi | paratha |
khichdi | daliya | paan | bhaat | rice | fruit | egg | snack | snacks | kharid | kharida |
kharidi | khareed | chhutti | chutti | salah | bought | paise | paisa | rupaye | rupaya
```
Added - Devanagari (22):
```
सब्जी | दाल | दही | फल | बिस्कुट | ब्रेड | जूस | लस्सी | पराठा | खिचड़ी | दलिया | पान |
भात | खरीद | खरीदी | खरीदा | छुट्टी | सलाह | पैसे | पैसा | रुपये | रुपया
```

*Size: 35 -> 89 entries.*

**Questions for the reviewer**
1. Which food / drink words are missing or wrong?

**All words of this list:**

Latin letters (58):
```
khana | khane | roti | chawal | nashta | nasta | chai | chay | paani | doodh | dudh |
bhojan | lunch | dinner | breakfast | tea | coffee | water | food | meal | milk | ate |
eat | eating | drink | drank | sabzi | sabji | dal | dahi | phal | fal | biscuit | bread |
juice | lassi | paratha | khichdi | daliya | paan | bhaat | rice | fruit | egg | snack |
snacks | kharid | kharida | kharidi | khareed | chhutti | chutti | salah | bought |
paise | paisa | rupaye | rupaya
```
Devanagari (31):
```
खाना | खाने | रोटी | चावल | नाश्ता | चाय | पानी | दूध | भोजन | सब्जी | दाल | दही | फल |
बिस्कुट | ब्रेड | जूस | लस्सी | पराठा | खिचड़ी | दलिया | पान | भात | खरीद | खरीदी |
खरीदा | छुट्टी | सलाह | पैसे | पैसा | रुपये | रुपया
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 16. UNSURE WORDS
*18 entries after cleaning (`unsure`).*

The elder is not sure: "shayad le li", "mujhe lagta hai le li", "yaad nahi". A reply with one of these can never be "taken" and (Stage 2) not "not taken" either. **A separate list from the negations on purpose.** Matched on the WHOLE reply.

**Changed after your review**
- Applied as in your list 16: keep, add nothing more for now ("pata" can also mean "address").

*New list: it did not exist in the first draft.*

**Questions for the reviewer**
1. Is every word a sign of doubt?

**All words of this list:**

Latin letters (12):
```
shayad | lagta | lagti | yaad | pata | malum | maloom | maybe | perhaps | probably |
think | guess
```
Devanagari (6):
```
शायद | लगता | लगती | याद | पता | मालूम
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 17. MISSED ("the dose slipped away")
*19 entries after cleaning (`missed`).*

"dawai chhoot gayi", "miss ho gayi". Counted as "not taken" ONLY when the same statement has a medicine word or a qualifier ("BP wali chhoot gayi"); "chhoot gaya" alone can be about something else. That condition cannot be written as a plain list, so these phrases have their own list for Stage 2.

**Changed after your review**
- **Clash resolved in revision 1c (was D1).** The cleaning now keeps "chh", so "chhoot gaya" (cleaned: chhot gaya) is no longer the injury word "chot". A Latin "dawai chhoot gayi" is MISSED and raises NO help alert. Both lists are exactly as you approved; `chot` was not deleted.
- **Known limitation:** "choot gaya" (one c-h) is read as "chot" and raises a help alert instead of MISSED (the over-alert direction). "chut gaya" is not recognised at all (asked again). Neither spelling was added; please say if you want them.

*New list: it did not exist in the first draft.*

**Questions for the reviewer**
1. Are these natural ways to say a dose was missed?

**All words of this list:**

Latin letters (13):
```
chhoot gaya | chhoot gayi | chhoot gai | chhoot gaye | chhut gaya | chhut gayi |
chhut gai | chhut gaye | miss ho gaya | miss ho gayi | miss ho gai | missed | skipped
```
Devanagari (6):
```
छूट गया | छूट गई | छूट गयी | छूट गए | मिस हो गया | मिस हो गई
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 18. COLOUR AND SIZE WORDS (describing a pill)
*31 entries after cleaning (`descriptors`).*

"peeli goli", "chhoti wali". The system cannot match this to the caregiver's names for the medicines, so such a reply must be "unclear", never "taken". ("pili" = yellow, "pi li" = drank: the space matters.)

**Changed after your review**
- As in your list 14 (P2): colours and sizes in both scripts.
- **Revision 1c:** with "chh" kept, "chhoti" and "choti" are two different words, so both are listed (`choti` is new, `chhoti` was already there).

*New list: it did not exist in the first draft.*

**Questions for the reviewer**
1. Any other colour or size word an elder would use?

**All words of this list:**

Latin letters (17):
```
peeli | peela | pili | safed | lal | lali | hari | hara | neeli | neela | gulabi | kali |
chhoti | choti | badi | bada | gol
```
Devanagari (14):
```
पीली | पीला | सफेद | लाल | हरी | हरा | नीली | नीला | गुलाबी | काली | छोटी | बड़ी | बड़ा |
गोल
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## 19. MEDICINE WORDS (building block)
*31 entries after cleaning (`medicine_words`).*

The words for "medicine / tablet". They are used to build lists 5 and 13, and Stage 2 uses them for the food rule and for qualifiers. `tab` was removed (it means "then").

**Changed after your review**
- Removed `tab`. Added the plurals goliyan / dawaiyan / dawayein / dawaen (and Devanagari) and the spelling दवायी. Unchanged in revision 1c ("tab" is an OTHER TIME word now, never a medicine word).

*New list: it did not exist in the first draft.*

**Questions for the reviewer**
1. Is any common medicine word missing?

**All words of this list:**

Latin letters (19):
```
dawai | dawa | davai | dava | dawayi | davayi | goli | medicine | medicines | tablet |
tablets | capsule | pill | pills | syrup | goliyan | dawaiyan | dawayein | dawaen
```
Devanagari (12):
```
दवा | दवाई | गोली | टेबलेट | टैबलेट | कैप्सूल | मेडिसिन | सिरप | गोलियां | दवाइयां |
दवाएं | दवायी
```

**Reviewer's answer:** keep as is  /  remove: ______  /  add: ______

## Approved entries that are not written out (they are found all the same)
An entry of your sheet that cleans to the SAME words as another entry would be a duplicate. It is not written twice, but it is found, and a test checks every row below. ("covered by" = the entry that holds the same cleaned words.)

**`negations`** (8):
```
nahin = nahi | nahee = nahi | nhi = nahi | नही = नहीं | नहिं = नहीं | नहि = नहीं | nhin = nahi |
nehi = nahi
```
**`question`** (3):
```
ya nahin = ya nahi | ya nhi = ya nahi | या नही = या नहीं
```
**`help`** (8):
```
sans = saans | ११२ = 112 | १०८ = 108 | theek nahin = theek nahi | thik nahin = thik nahi |
theek nhi = theek nahi | thik nhi = thik nahi | ठीक नही = ठीक नहीं
```
**`repeat`** (8):
```
samajh nahin aaya = samajh nahi aaya | samajh nhi aaya = samajh nahi aaya |
samjh nhi aaya = samjh nahi aaya | samaj nhi aaya = samaj nahi aaya | समझ नही आया = समझ नहीं आया |
समझ नही आई = समझ नहीं आई | सुनाई नही दिया = सुनाई नहीं दिया | आवाज नही आ रही = आवाज नहीं आ रही
```
**`affirmative`** (2):
```
han = haan | hanji = haanji
```
**`future`** (2):
```
bad mein = baad mein | bad me = baad me
```
**`extra_dose`** (37):
```
adhi = aadhi | adha = aadha | bar bar = baar baar | do bar = do baar | 2 bar = 2 baar
```
Made by the building blocks (the number words and the medicine words), so not written out again (32):
```
do goli | do goliyan | do tablet | do tablets | do dawai | do capsule | teen goli | teen tablet |
dono goli | dono goliyan | dono dawai | dono tablet | two tablets | two tablet | two pills |
two pill | three tablets | three pills | 2 goli | 2 tablet | 2 tablets | 2 pills | दो गोली |
दो गोलियां | दो टेबलेट | दो टैबलेट | दो दवाई | तीन गोली | तीन गोलियां | दोनों गोली | दोनों गोलियां |
दोनों दवाई
```
**`other_activity`** (1):
```
daal = dal
```

## Resolved in revision 1c

**D1. `chot` (injury) and `chhoot gaya` (slipped away) were the same word after cleaning**
- Fixed in revision 1c: the cleaning keeps "chh" ("chhoot" -> "chhot", "chot" stays "chot"). `chot` and `chot lagi` are still in the help list; "chhoot gayi" is MISSED with no help alert. Limitation: "choot gaya" (one c-h) reads as "chot" and alerts; "chut gaya" is not recognised.

**D2. Three replies passed with no blocking word**
- Fixed in revision 1c: `tab` / `तब` (other time), the money words (other activity), and a digit stuck to a letter is split ("2goli" = "2 goli"). Known costs: "BP ki goli tab le li" is asked again; "108mg" raises a help alert.

## Needs your decision (nothing below was changed)

**D3. The extra no-fillers of the sheet were NOT applied**
- What: main, mai, ab, aaj, beta, beti, मैं, अब, आज, बेटा, बेटी. "main nahi" can mean "I am not", and a false "not taken" could lead to a second dose. The sheet itself says "test first". Only the spellings of "maine" were added. **Still excluded in revision 1c, as instructed.**
- Options: Approve them one by one after a Hindi reader has looked at the example replies, or keep them out. A test pins the current state.

**D4. Devanagari "खा चुके" is NOT added (waiting for a Hindi reviewer)**
- What: The sheet lists the Latin "kha chuke" but only "खा चुका" and "खा चुकी" in Devanagari. The project lead asked to add "खा चुके" only after the Hindi reviewer confirms its natural usage. No reviewer has confirmed it, so it is NOT in TAKEN_ENDINGS. A test pins its absence ("गोली खा चुके" is not found as taken; the elder would be asked again). Adding to TAKEN is the direction that needs the most care.
- Options: **Question for the Hindi reviewer:** is "गोली खा चुके" / "दवाई खा चुके" natural Hindi for "I have already taken it", or does "चुके" here normally mean a plural / respectful subject (e.g. "वे खा चुके") that would not be an elder's own report? If natural: one line in TAKEN_ENDINGS and the matching test is updated.

**D5. "ki / ka / ke" are everyday words**
- What: They are listed as qualifiers (your list 14). Stage 2 must count them only when a medicine word follows ("sugar ki goli"), not in "khane ke baad". Stage 1 only finds the word.
- Options: Nothing to decide now; recorded for Stage 2.

**D6. Doubled-letter squeezing merges a few real words**
- What: "fell off / over / from / in" also matches "feel off ..." (more alerts, the safe direction); "teen" (three) = "ten"; "saas" cleans to "sas" (the bare word is not help anyway).
- Options: Accepted; pinned by tests.

**D7. Notes for Stage 2 (not built)**
- What: Check repeat requests before the extra-dose words ("phir bolo"; 109 of the 169 repeat phrases contain an extra-dose word: dobara, dubara, phir, fir, again, दोबारा, दुबारा, फिर). Forgot / missed count as "not taken" only under the conditions in the sheet. The self-harm phrases are in the help list; what the system SAYS is a mentor decision. `tab` / `तब` and the money words are only FOUND in Stage 1; Stage 2 must apply them as blockers.
- Options: No action now.

**D8. Items that still need a native Hindi reader**
- What: The Latin spellings of the number words (do, teen, chaar, paanch, chhe, che, chhah, chah, saat, aath, nau, das, dus, dono, both) are typical typings I chose; the Devanagari spellings of every new entry were taken from your sheet, not independently checked; the "Approved by" line of your sheet is still blank.
- Options: Please have a Hindi reader confirm before Stage 2.

**D9. A nukta typed after a vowel sign**
- What: The nukta is ignored only directly after the five letters ज, फ, ख, ड, ढ. If a keyboard types the nukta after a vowel sign (an odd order) it is kept. I have not seen this in practice.
- Options: No action unless you see it in the browser simulator.

**D10. Typings added in revision 1c only because "chh" is no longer squeezed**
- What: `che goli` / `chah goli` (6 pills; "che" can also be a Marathi word, but it only counts next to a medicine word), `andhera cha` ("andhera chha", dizzy), `achha` (yes), `choti` (small), `chutti`, `pichle`, `pichli`. They are spellings I chose so that nothing that used to be found is lost. They are in the safe direction for blockers and help, and harmless for the yes-words.
- Options: A Hindi reader: keep, remove or correct? (Removing `che`, `chah` or `andhera cha` would be the unsafe direction.)

**D11. Known limitations of revision 1c (pinned by tests, not hidden)**
- What: (1) "choot gaya" and "chut gaya" are not MISSED spellings: "choot gaya" alerts as "chot", "chut gaya" is asked again. (2) "108mg" raises a help alert (108 = ambulance number). (3) "goli2" (number AFTER the word) is split but is not an extra-dose phrase, as "goli 2" never was. (4) Typed spellings of other "chh" words that are not listed are simply unrecognised and the elder is asked again. (5) Stage 1 only FINDS words: the blockers `tab` and the money words do nothing until Stage 2.
- Options: Say if you want any of these spellings added; each one is a one-line change.

## Marathi (not in Stage 1)
Marathi will be added only after a Marathi-speaking reviewer has checked **every** phrase and every fixed spoken response (approved decision 1). Until then the system will not claim Marathi understanding. Please do not assume the Hindi lists above carry over.

## Where each list will be used (for the curious)
Stage 2 applies the lists in a fixed order: help first, then questions, then "taken and not taken in the same statement" conflicts, then clear "not taken", then repeat requests, then any other reply containing "no" (unclear), then replies about another medicine / time / dose, then clear "taken", then yes-words alone, then everything else (asked again). The full rule table is in the Milestone 4 plan document. **Stage 2 is not written yet.** One ordering note from your sheet is already recorded: repeat requests are checked before the extra-dose words.
