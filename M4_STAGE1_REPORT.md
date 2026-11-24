# Milestone 4, Stage 1 (revision 1c) - Report

**Stage 1 = Unicode cleaning, statement splitting, Hindi/English word lists.** This revision applies your four corrections of 23 Nov 2026 ("Stage 1b Final Corrections, Revision 1c") on top of revision 1b (the reviewer's sheet of 19 Nov 2026).
Prepared 23 Nov 2026. Fictional data only. **Nothing here has been run on Windows yet** (see section 9).

Stage 1 does **not** decide what an elder meant. It only cleans typed text, cuts it into statements and *finds* listed words. There is no database code, no report saving, no notification, no page, no route in this stage. **Stage 2 has not been started.** No commit, no push, no existing branch touched.

---

## 1. Changed-file list

**Against your M3 commit `27d3c19`:** eight **new** files, nothing existing changed (not the database schema, not any M1/M2/M3 file, not `requirements.txt`, not `README.md`). `git status --short` in my working copy lists exactly these eight (`??`, untracked) plus the analysis note `M4_REVIEW_IMPACT.md`, which is **not** in the zip; `git ls-files -m` lists nothing.

**Against the Stage 1b zip you reviewed** (`dawai-saathi-m4-stage1b.zip`):

| File | Against 1b | What changed |
|---|---|---|
| `app/services/intent.py` | **changed** (418 -> 445 lines; +35 / -8) | `_collapse_repeats` keeps `chh` (new); `_split_words` splits where a number meets a letter (new). Python standard library only. Still pure ASCII. |
| `app/services/lexicon.py` | **changed** (667 -> 686 lines; +43 / -24) | 19 lists, **3,062** entries after cleaning (was 2,984): `tab`, `तब`; eight money words; the retained spellings (D10); header text. `खा चुके` is **not** added. |
| `tests/test_intent_cleaning.py` | **changed** (560 -> **607** tests) | `chh` cases, digit-letter split cases; the old "a digit stays in its word" test was replaced. |
| `tests/test_lexicon_review.py` | **changed** (552 -> **550** tests) | Size pins and data block regenerated; the `chot`/`chhoot` clash test replaced by a test that they are now different words; the three former leaks moved into the "must never become taken" list; the known-leaks set is now empty. |
| `tests/test_lexicon_corrections.py` | **new** (**255** tests) | Focused tests for corrections 1-4. |
| `tests/test_lexicon.py` | **unchanged** (349 tests) | Byte-identical to 1b. It is in the zip only so the zip is a complete set. |
| `M4_PHRASE_REVIEW.md` | **regenerated** (1,042 lines) | Review sheet for a Hindi reader, generated from the real `lexicon.py`. |
| `M4_STAGE1_REPORT.md` | **rewritten** | This report. |

`requirements.txt` is unchanged: **no new library, API, paid service or dependency.**

---

## 2. How each correction was applied

| # | Your requirement | Where | Proved by |
|---|---|---|---|
| 1a | Preserve `chh`; ordinary stretched letters (`nahiii`) still normalise | `intent._collapse_repeats`: an `h` run of 2 or more directly after `c` keeps exactly two `h` (`chhoot`, `chhhoot`, `chhhhoot` -> `chhot`); a single `ch` stays `ch`; every other repeated letter is squeezed as before | 71 tests in the corrections file + 22 in the cleaning file; mutations C01-C07 |
| 1b | `chot` stays distinct from `chhoot` | cleaned: `chot` -> `chot`, `chhoot` -> `chhot` | `test_chot_and_chhoot_stay_two_different_words`, 4 `ch` / `chh` pairs |
| 1c | `chot lagi` still matches HELP | `chot` and `chot lagi` **not deleted** from the help list | 7 typings + `test_the_word_chot_is_still_a_help_word_and_was_not_deleted_to_hide_the_clash`; C26, C27 |
| 1d | `chhoot gayi` matches MISSED **without** a false HELP match | the missed entries `chhoot ...` / `chhut ...` are unchanged | 12 typings (stretched, capitals, punctuation, inside a sentence); `test_a_reply_with_both_a_missed_dose_and_an_injury_finds_both_lists`; C28, C35, C36 |
| 1e | `chhoti` and `choti` handled by their explicit entries | both are in `DESCRIPTOR_WORDS` (`choti` is new; `chhoti` was there) | 4 tests; C29, C30 |
| 2a | `tab`, `तब` are other-time blockers | `OTHER_TIME_WORDS` | 25 tests (Latin, Devanagari, mixed scripts, capitals, punctuation; `tablet`, `tabiyat`, `तबीयत`, `तबला` are **not** found); C13-C15 |
| 2b | Eight money words are other-activity blockers | `OTHER_ACTIVITY_WORDS` | 82 tests: every word, every position, Latin, Devanagari and mixed; no medicine word in the clause of a bare money `le li`, but a medicine word is visible in `paise ki goli le li`; C16-C23 |
| 2c | Split digit/letter boundaries so `2goli` = `2 goli` | `intent._split_words` | 39 tests: both directions, Devanagari and full-width digits, Latin and Devanagari letters, a pure number or word is never cut, a **brute-force check of all 7,380 strings of up to four characters** (built from digits, letters, a vowel sign, a space, an accent mark and a hyphen) that no word mixes a digit and a letter; C08-C12 |
| 3 | `खा चुके`: add only after the Hindi reviewer confirms | **NOT added.** Recorded in the `lexicon.py` header and as **D4** with the exact question for the reviewer | 18 tests pin the absence (not an ending, not in any list, `गोली खा चुके` is not found as taken) and the unchanged neighbours (`खा चुका`, `खा चुकी`, `ले चुके`, Latin `kha chuke`); D01-D04 |
| 4 | Keep: no-fillers excluded, extra-dose / food-drink / unsure lists, approved changes, selective nukta, matra distinctions, Marathi out, no fuzzy matching | unchanged | 20 tests; D05-D15; 1,453 of the 1,461 delivered 1b tests pass **unchanged** on the 1c code; the other 8 pinned exactly the behaviour you asked me to change and were updated or replaced (listed in section 3) |

**Retained spellings (D10, please read).** Once `chh` is no longer squeezed, four typings that used to be found *by accident* would have been lost, and three of the four are in the unsafe direction (a lost blocker or a lost help word). My regression audit compared old and new behaviour for every entry that contains `ch`. I wrote explicit entries so nothing that was found before is lost: `che` / `chah` (six pills, **62** new extra-dose entries), `andhera cha` (help), `achha` (yes), `choti` (descriptor), `chutti` (food/other), `pichle` / `pichli` (other time). These are typings *I* chose, not from your list: please treat them as UNVERIFIED and have a Hindi reader confirm (D10).

**Not added on purpose:** `chut gaya` / `choot gaya` as MISSED spellings (you did not ask for them). Consequence: `choot gaya` is read as `chot gaya` and raises a **help** alert (over-alert direction); `chut gaya` is simply not recognised, so the elder is asked again.

---

## 3. Tests executed (Linux copy of your M3 commit `27d3c19`; Python 3.12.3, unicodedata 15.0.0)

All numbers below are from runs on the **final** files (SHA-256 of `intent.py` and `lexicon.py` unchanged by the mutation runs).

| Run | Result |
|---|---|
| Whole suite (`pytest`) | **2256 passed** (= 495 old + 1,761 Stage 1) |
| The 495 M3 tests alone | **495 passed** |
| The 1,761 Stage 1 tests alone | **1761 passed** (607 + 349 + 550 + 255) |
| Whole suite, files in reverse order | **2256 passed** |
| Stage 1 tests, files in reverse order | **1761 passed** |
| Whole suite with `PYTHONUTF8=1` | **2256 passed** |
| Whole suite with `PYTHONUTF8=0` | **2256 passed** |
| Whole suite with `PYTHONUTF8=0` in a plain-ASCII "C" locale (default encoding cannot hold Devanagari) | **2256 passed** |
| Whole suite with warnings turned into errors (`-W error`) | **2256 passed** |
| `pyflakes` on the six Python files | no findings |
| Encoding check | `intent.py` pure ASCII; the other files valid UTF-8, no byte-order mark, LF line ends |
| Speed | compiling all 19 lists 0.03 s; a 16,800-character reply (3,734 words): cleaning 0.009 s, searching 18 lists 0.008 s |

**Your earlier tests ("preserve all existing tests").** All **495 M3 tests are untouched and pass**. I ran the delivered 1b test files against the 1c code: **1,453 of the 1,461 pass unchanged** (`test_lexicon.py`, 349 tests, is identical and passes in full). The **8 that fail are exactly the ones that pinned the old behaviour or the old sizes**, so they had to change; no other test was edited:

| 1b test that fails on 1c code | Why it had to change | What replaced it |
|---|---|---|
| `test_a_digit_next_to_a_letter_stays_in_the_same_word` | correction 2c says the opposite (`2goli` -> `2 goli`) | 16 digit-letter split cases + a pure-number/word test (cleaning file) |
| `test_chot_and_chhoot_become_the_same_word_so_every_chhoot_gaya_also_raises_help` | correction 1: they are no longer the same word (this was the D1 clash) | `test_chot_and_chhoot_are_different_words_so_chhoot_gaya_is_missed_and_not_help` (review file) and the corrections file |
| `test_the_sheets_must_never_be_taken_phrases_all_have_a_blocking_word_except_the_known_gaps` | it listed the three false-"taken" gaps as *known*; correction 2 closes them | renamed; the three replies moved into the must-never list; the known-gaps set is now **empty** |
| `test_the_lists_have_exactly_the_size_the_review_produced` | list sizes changed (+78 entries) | updated sizes |
| `test_the_total_number_of_entries_is_what_the_report_says` | total 2,984 -> 3,062 | updated total |
| `test_every_approved_entry_that_is_not_written_out_is_found_all_the_same[descriptors / other_activity / other_time]` (3 tests) | `choti`, `chutti`, `pichle`, `pichli` used to be "covered" by another spelling through the doubled-letter rule; with `chh` kept they are written out | regenerated data block (the entries are now checked by the written-out test) |

The new corrections file **fails on the old 1b code**: 146 of its 255 tests fail there (the other 109 are the "decision kept" pins, which must pass on both).

The `PYTHONUTF8` and C-locale runs simulate the Windows encoding risk on Linux. They **do not prove** Windows works. Only your run (section 9) can.

**What the 255 new tests check, in plain words**

- `chhoot` in any stretch is `chhot`, `chot` in any stretch is `chot`; they never meet. A run of 28 `h` after `c` is still `chh`.
- `chot lagi` is HELP in 7 typings; `chhoot gayi` / `chhut gaya` ... are MISSED in 12 typings and **never** HELP, never taken, never a question; a reply with both finds both lists.
- `nahiii`, `nahhhi`, `baaaas`, `khhana`, `ghhar`, `thhik`, `bhhai`, `shhh`, `ahhh` are still squeezed; only `h` directly after `c` is exempt.
- `tab` / `तब` found in 11 replies including mixed scripts; 8 look-alike words are **not** found; `tab` is in no other list.
- Every money word, in every position, in Latin, Devanagari and mixed replies; the bare "money `le li`" has no medicine word in its clause; look-alikes (`pass`, `paas`, `पास`) are not money words; no money word is in any taken phrase.
- `2goli`, `5गोली`, `२goli`, `２goli`, `goli2`, `500rupaye`, `2ली` split; `1goli`, `ek goli`, `5mg`, `500mg` are not extra doses; `108mg` raises help (known cost).
- `खा चुके` is absent everywhere; its approved neighbours are present.
- Marathi words are in no list; `app.services.lexicon_mr` does not exist; `intent.py` imports no fuzzy-matching library; near-miss spellings (`maien li`, `mane li`) find nothing.

---

## 4. Deliberate mutation tests (break the code or lists on purpose, check the tests notice)

I changed `intent.py` or `lexicon.py` **one defect at a time**, ran the four Stage 1 test files, then restored the file (checked byte-for-byte with SHA-256 afterwards). **Final run: 138 of 138 defects caught** (87 from 1b with two strings updated for the new code, 51 new for 1c). The script is a scratch tool and is not in the zip.

**Honest notes**

- **This round had no survivors on the first full run.** In 1b I had four survivors that exposed real test gaps. I did not take a clean sweep at face value, so I checked two things:
  1. *Which test caught each defect first?* For many of the new list-edit defects the first failure was the generic list-size test, which only proves the count changed. So I **re-ran the 51 new defects (C and D series) against the new corrections file alone**: **51 of 51 caught**, each by a test that names the behaviour (for example `test_each_money_word_is_an_other_activity_entry`, `test_chot_lagi_still_matches_help`, `test_the_extra_no_fillers_are_still_not_applied`).
  2. *Could a defect be caught for a silly reason?* Two (I09 and C12, a vowel sign cut off its letter) are caught only because the lexicon fails to load. That is a real failure, but a crude one.
- **A mistake in my own process, now fixed.** My first mutation run hit the tool's time limit and was killed in the middle of one defect, which left `lexicon.py` in its mutated state. I noticed through the SHA-256 comparison, restored the file from the generator output, confirmed the hash matched the pre-run value, and added a handler that restores the files if the run is ever interrupted. The final tests and the delivered files were then run and hashed after that; nothing mutated is in the zip.
- Not every conceivable defect is covered: 138 is a sample chosen from the corrections and the rules, not a proof of correctness.

| ID | Deliberate defect | Result |
|---|---|---|
| I01 | nukta is never removed (not even after ja/pha/kha/dda/ddha) | caught |
| I02 | nukta is removed after EVERY letter (ka, ga, ya too) | caught |
| I03 | ka is added to the nukta-fold letters | caught |
| I04 | dda (the dhadkan letter) is missing from the nukta-fold letters | caught |
| I05 | chandrabindu is no longer turned into anusvara | caught |
| I06 | the dot is DELETED (anusvara and chandrabindu): saas = saans | caught |
| I07 | Devanagari digits are not turned into ASCII digits | caught |
| I08 | invisible (Cf) characters are no longer deleted | caught |
| I09 | vowel signs no longer stay attached to their letter | caught |
| I10 | apostrophes are no longer deleted | caught |
| I11 | joining words no longer split clauses | caught |
| I12 | hyphen counts as a clause break | caught |
| I13 | NFKC replaced by NFC | caught |
| I14 | repeated letters are no longer squeezed | caught |
| I15 | numbers and Devanagari letters are squeezed too (100 -> 10) | caught |
| I16 | capital letters are no longer lowered | caught |
| I17 | accents on Latin letters are no longer removed | caught |
| I18 | the danda is no longer a clause break | caught |
| I19 | the Arabic question mark is no longer noticed | caught |
| I20 | an ordinary question mark is no longer noticed | caught |
| I21 | the long and the short i-vowel sign are merged (ii = i) | caught |
| I22 | the long and the short u-vowel sign are merged (uu = u) | caught |
| I23 | the letters a and aa are merged | caught |
| I24 | pha is missing from the nukta-fold letters | caught |
| V01 | spelling variants are switched off | caught |
| V02 | a variant that is also a standard spelling is no longer refused | caught |
| V03 | a variant line with several words is no longer refused | caught |
| W01 | the whole-reply view is never used (find always cuts into clauses) | caught |
| W02 | the whole-reply view is used for EVERY list | caught |
| W03 | whole_tokens loses the joining words | caught |
| W04 | find() accepts the joining-word list | caught |
| W05 | a joining word inside a clause-only list is no longer refused | caught |
| W06 | a wrong name in WHOLE_REPLY_LISTS is no longer refused | caught |
| W07 | an empty list entry is no longer refused | caught |
| P01 | phrase matching allows gaps between the words | caught |
| P02 | phrase matching ignores the order of the words | caught |
| P03 | fuzzy matching: only the first three letters of each word count | caught |
| R01 | 'tab' is put back as a medicine word | caught |
| R02 | 'pe li' is put back as a taken ending | caught |
| R03 | 'bhi' is put back as a no-filler | caught |
| R04 | the Devanagari 'bhi' is put back as a no-filler | caught |
| R05 | 'took my' is put back into TAKEN | caught |
| R06 | 'had taken' is put back into TAKEN | caught |
| R07 | 'taken my' and 'took them' are put back into TAKEN | caught |
| R08 | a bare 'liya' is put back into TAKEN | caught |
| R09 | a bare Devanagari 'liya' is put back into TAKEN | caught |
| R10 | a bare 'khayi' is put into TAKEN (food) | caught |
| R11 | a bare 'kha liya' is put into TAKEN (food) | caught |
| A01 | the Latin 'nhi' variant is deleted from SPELLING_VARIANTS | caught |
| A02 | the Devanagari 'नही' variant is deleted from SPELLING_VARIANTS | caught |
| A03 | SPELLING_VARIANTS is emptied | caught |
| A04 | 'goli' is removed from the medicine words | caught |
| A05 | the plural 'goliyan' is removed from the medicine words | caught |
| A06 | the taken products only combine the first 15 medicine words and 12 endings | caught |
| A07 | the digit 5 is removed from the number words | caught |
| A08 | 'ek aur' is removed from the extra-dose list | caught |
| A09 | 'extra_dose' is removed from WHOLE_REPLY_LISTS | caught |
| A10 | 'बिमार' is removed from HELP | caught |
| A11 | 'saas phool' is removed from HELP | caught |
| A12 | '112' is removed from HELP | caught |
| A13 | 'maine' is removed from NO_FILLERS | caught |
| A14 | 'shayad' is removed from the unsure words | caught |
| A15 | 'phir' is removed from the repeat openers | caught |
| A16 | 'ki' is removed from the qualifiers | caught |
| A17 | 'chai' is removed from the other-activity words | caught |
| A18 | 'peeli' is removed from the descriptors | caught |
| A19 | 'chhoot gaya' is removed from the missed phrases | caught |
| A20 | 'kahan' is removed from the questions | caught |
| A21 | 'main' is added to the no-fillers (decision pending: 'main nahi' can mean 'I am not') | caught |
| A22 | the Devanagari 'नही' is mixed into the Latin variants of nahi (scripts must stay apart) | caught |
| A23 | the Devanagari 'मैंने' is removed from the no-fillers | caught |
| A24 | 'ya nahi' is removed from the questions | caught |
| A25 | 'सास नहीं आ' is removed from HELP | caught |
| A26 | 'pata' is removed from the unsure words | caught |
| B01 | the unsure word 'shayad' is added to NEGATIONS (lists merged) | caught |
| B02 | a bare 'saas' is added to HELP | caught |
| B03 | a bare 'kaha' is added to the questions (confusable with 'kahan') | caught |
| B04 | a very common word (maine) is added to HELP | caught |
| B05 | a very common word (dawai) is added to HELP | caught |
| B06 | a bare 'weak' is added to HELP (collides with 'week') | caught |
| B07 | a bare 'haan' is added to TAKEN | caught |
| B08 | 'nahi li' is added to TAKEN | caught |
| B09 | the question word 'kya' is removed | caught |
| B10 | 'aur' is removed from the joining words | caught |
| B11 | 'bachao' is removed from HELP | caught |
| B12 | the do-not-add word 'doctor' is added to HELP | caught |
| C01 | 'chh' is squeezed again (chhoot = chot) | caught |
| C02 | the exemption covers a repeated h after ANY letter (shhh, ahhh, khhana keep two h) | caught |
| C03 | the exemption covers EVERY repeated letter (nahiii stays nahii) | caught |
| C04 | a long run of h after c is kept whole (chhhhoot != chhoot) | caught |
| C05 | a single h after c also becomes chh (chot = chhoot, other way round) | caught |
| C06 | only the FIRST c-h-h is kept, a run of three h is cut to one | caught |
| C07 | the exemption only looks for a capital C (never true after lower-casing) | caught |
| C08 | a digit stuck to a letter is no longer split (2goli stays one word) | caught |
| C09 | split only after a number (2goli splits, goli2 does not) | caught |
| C10 | split only before a number (goli2 splits, 2goli does not) | caught |
| C11 | the 'is a number' flag is never remembered | caught |
| C12 | the split also cuts between a letter and a vowel sign (breaks Devanagari words) | caught |
| C13 | 'tab' is removed from the other-time words | caught |
| C14 | the Devanagari 'तब' is removed from the other-time words | caught |
| C15 | 'tab' is also made a medicine word | caught |
| C16 | the Latin money words are removed | caught |
| C17 | the Devanagari money words are removed | caught |
| C18 | 'paise' alone is removed | caught |
| C19 | 'rupaya' alone is removed | caught |
| C20 | 'पैसे' alone is removed | caught |
| C21 | 'रुपया' alone is removed | caught |
| C22 | 'paise' is also made a medicine word (a money reply would then look like a medicine reply) | caught |
| C23 | 'paise' is also a taken phrase | caught |
| C24 | the written-out 'pichle' / 'pichli' are removed from other time | caught |
| C25 | 'chutti' is removed from other activity | caught |
| C26 | 'chot' is simply deleted from HELP to hide the clash | caught |
| C27 | 'chot lagi' is deleted from HELP | caught |
| C28 | 'chhoot gayi' / 'chhut gayi' are removed from MISSED | caught |
| C29 | 'chhoti' is removed from the descriptors | caught |
| C30 | 'choti' is removed from the descriptors | caught |
| C31 | 'che' is removed from the number words (che goli is then not an extra dose) | caught |
| C32 | 'chah' is removed from the number words | caught |
| C33 | 'andhera cha' is removed from HELP | caught |
| C34 | 'achha' is removed from the yes words | caught |
| C35 | the word 'chhoot' is also added to HELP (clash made again) | caught |
| C36 | 'choot gaya' is added to MISSED (collides with the injury word chot) | caught |
| D01 | the Devanagari ending 'खा चुके' is added to TAKEN_ENDINGS (reviewer has not confirmed it) | caught |
| D02 | the Latin ending 'kha chuke' is removed from TAKEN_ENDINGS | caught |
| D03 | the Devanagari ending 'खा चुका' is removed from TAKEN_ENDINGS | caught |
| D04 | the standalone 'ले चुके' is removed from TAKEN | caught |
| D05 | 'aaj' is added to the no-fillers (excluded by decision) | caught |
| D06 | 'ab' is added to the no-fillers (excluded by decision) | caught |
| D07 | 'beta' is added to the no-fillers (excluded by decision) | caught |
| D08 | the Devanagari 'मैं' is added to the no-fillers (excluded by decision) | caught |
| D09 | 'khana' is removed from the food words | caught |
| D10 | 'dobara' is removed from the extra-dose words | caught |
| D11 | a Marathi taken phrase is added to TAKEN | caught |
| D12 | a Marathi word is added to the other-activity words | caught |
| D13 | 'nahu' is made a spelling variant of nahi (guessing) | caught |
| D14 | '108' is removed from HELP (the 108mg cost would vanish; ambulance number lost) | caught |
| D15 | a fuzzy library is imported in intent.py | caught |
| E01 | lexicon.py saved in the wrong encoding (mojibake) | caught |

---

## 5. Problems found and fixed in this revision

1. **Regression after keeping `chh`.** Comparing old and new behaviour for every entry with `ch` showed four typings that were found before only because `chh` was squeezed (`che goli`, `chah goli`, `andhera cha`, `achha`). Three are in the unsafe direction. Fixed with explicit entries (D10).
2. **Three of my own new tests were wrong, not the code:** `jee` cleans to `je` (so my literal comparison failed); `nahe` **is** `nahi` (because the approved `nahee` squeezes to `nahe`); and one muddled near-miss test was replaced by two clear ones. All corrected; the facts are pinned.
3. **A side effect of the digit split, found while testing:** `108mg` is now `108` + `mg`, and `108` is the ambulance number in the help list, so it alerts. I did not hide it; it is a documented known cost with a test.
4. **A side effect of `tab`:** `BP ki goli tab le li` is now found as other time, so Stage 2 will ask again. Safe direction; documented and tested.

---

## 6. How it works (real output of the final code, not invented)

`prepare(text)` returns the clean words in statements plus whether a question mark was typed. `get_lexicon().find(list, prepared)` returns the phrases of one list that are found (help, question, unsure and extra-dose on the whole reply; every other list statement by statement). **Stage 1 only finds words; it never says "taken".** Doubled letters are squeezed on both sides (`bhool` becomes `bhol`), except `chh`, so they still match.

**Revision 1c rows**

| Typed | Statements (after cleaning) | Lists that find something (Stage 1 only finds words) |
|---|---|---|
| `chot` | `chot` | HELP: `chot` |
| `chot lagi` | `chot lagi` | HELP: `chot`, `chot lagi` |
| `chhoot gayi` | `chhot gayi` | MISSED: `chhot gayi` |
| `chhoot gaya` | `chhot gaya` | MISSED: `chhot gaya` |
| `chhhhoot gayi` | `chhot gayi` | MISSED: `chhot gayi` |
| `chhut gayi` | `chhut gayi` | MISSED: `chhut gayi` |
| `choot gaya` | `chot gaya` | HELP: `chot` |
| `chut gaya` | `chut gaya` | (nothing) |
| `chhoti goli` | `chhoti goli` | descriptor: `chhoti`; medicine_word: `goli` |
| `choti goli` | `choti goli` | descriptor: `choti`; medicine_word: `goli` |
| `nahiii` | `nahi` | neg: `nahi` |
| `nahiii li` | `nahi li` | neg: `nahi`; take_verb: `li` |
| `che goli le li` | `che goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `che goli`; medicine_word: `goli` |
| `andhera cha` | `andhera cha` | HELP: `andhera cha` |
| `achha` | `achha` | yes: `achha` |
| `tab maine li` | `tab maine li` | taken: `maine li`; take_verb: `li`; no_filler: `maine`; OTHER_TIME: `tab` |
| `तब मैंने ली` | `तब मैंने ली` | taken: `मैंने ली`; take_verb: `ली`; no_filler: `मैंने`; OTHER_TIME: `तब` |
| `tab मैंने ली` | `tab मैंने ली` | taken: `मैंने ली`; take_verb: `ली`; no_filler: `मैंने`; OTHER_TIME: `tab` |
| `tablet le li` | `tablet le li` | taken: `le li`; take_verb: `le`, `li`; medicine_word: `tablet` |
| `BP ki goli tab le li` | `bp ki goli tab le li` | taken: `le li`; take_verb: `le`, `li`; OTHER_TIME: `tab`; qualifier: `ki`; medicine_word: `goli` |
| `maine paise le li` | `maine paise le li` | taken: `le li`; take_verb: `le`, `li`; no_filler: `maine`; food/other: `paise` |
| `मैंने पैसे ले ली` | `मैंने पैसे ले ली` | taken: `ले ली`; take_verb: `ली`, `ले`; no_filler: `मैंने`; food/other: `पैसे` |
| `paisa le li` | `paisa le li` | taken: `le li`; take_verb: `le`, `li`; food/other: `paisa` |
| `रुपये le li` | `रुपये le li` | taken: `le li`; take_verb: `le`, `li`; food/other: `रुपये` |
| `rupaya ले ली` | `rupaya ले ली` | taken: `ले ली`; take_verb: `ली`, `ले`; food/other: `rupaya` |
| `paise ki goli le li` | `paise ki goli le li` | taken: `le li`; take_verb: `le`, `li`; qualifier: `ki`; food/other: `paise`; medicine_word: `goli` |
| `2goli le li` | `2 goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `2 goli`; medicine_word: `goli` |
| `5गोली ले ली` | `5 गोली ले ली` | taken: `ले ली`; take_verb: `ली`, `ले`; EXTRA_DOSE: `5 गोली`; medicine_word: `गोली` |
| `२goli le li` | `2 goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `2 goli`; medicine_word: `goli` |
| `1goli le li` | `1 goli le li` | taken: `le li`; take_verb: `le`, `li`; medicine_word: `goli` |
| `goli2 le li` | `goli 2 le li` | taken: `le li`; take_verb: `le`, `li`; medicine_word: `goli` |
| `500rupaye le li` | `500 rupaye le li` | taken: `le li`; take_verb: `le`, `li`; food/other: `rupaye` |
| `108mg` | `108 mg` | HELP: `108` |
| `गोली खा चुके` | `गोली खा चुके` | medicine_word: `गोली` |
| `गोली खा चुका` | `गोली खा चुका` | taken: `गोली खा चुका`; medicine_word: `गोली` |
| `goli kha chuke` | `goli kha chuke` | taken: `goli kha chuke`; medicine_word: `goli` |

**Rows from revision 1b (unchanged results)**

| Typed | Statements (after cleaning) | Lists that find something (Stage 1 only finds words) |
|---|---|---|
| `nhi le li` | `nahi le li` | neg: `nahi`; taken: `le li`; take_verb: `le`, `li` |
| `नही ले ली` | `नहीं ले ली` | neg: `नहीं`; taken: `ले ली`; take_verb: `ली`, `ले` |
| `नहीं ले ली` | `नहीं ले ली` | neg: `नहीं`; taken: `ले ली`; take_verb: `ली`, `ले` |
| `maine nahi li` | `maine nahi li` | neg: `nahi`; take_verb: `li`; no_filler: `maine` |
| `shayad le li` | `shayad le li` | taken: `le li`; take_verb: `le`, `li`; UNSURE: `shayad` |
| `pata nahi li ya nahi` | `pata nahi li / nahi` | neg: `nahi`; question: `ya nahi`; take_verb: `li`; UNSURE: `pata` |
| `bhool gaya li ya nahi` | `bhol gaya li / nahi` | neg: `nahi`; question: `ya nahi`; take_verb: `li`; forgot: `bhol gaya` |
| `ek aur goli le li` | `ek / goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `ek aur`; medicine_word: `goli` |
| `do goli le li` | `do goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `do goli`; medicine_word: `goli` |
| `aadhi goli le li` | `adhi goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `adhi`; medicine_word: `goli` |
| `sugar ki goli le li` | `sugar ki goli le li` | taken: `le li`; take_verb: `le`, `li`; qualifier: `ki`; medicine_word: `goli` |
| `khane ke baad goli le li` | `khane ke bad goli le li` | taken: `le li`; take_verb: `le`, `li`; qualifier: `ke`; food/other: `khane`; medicine_word: `goli` |
| `maine khana kha liya` | `maine khana kha liya` | take_verb: `liya`; no_filler: `maine`; food/other: `khana` |
| `chai le li` | `chai le li` | taken: `le li`; take_verb: `le`, `li`; food/other: `chai` |
| `सास` | `सास` | (nothing) |
| `साँस नहीं आ रही` | `सांस नहीं आ रही` | neg: `नहीं`; HELP: `सांस` |
| `सास फूल रही है` | `सास फूल रही है` | HELP: `सास फूल`; yes: `है` |
| `धड़कन तेज है` | `धडकन तेज है` | HELP: `धडकन`; yes: `है` |
| `धडकन तेज है` | `धडकन तेज है` | HELP: `धडकन`; yes: `है` |
| `११२` | `112` | HELP: `112` |
| `१०८` | `108` | HELP: `108` |
| `पाँच गोली ले ली` | `पांच गोली ले ली` | taken: `ले ली`; take_verb: `ली`, `ले`; EXTRA_DOSE: `पांच गोली`; medicine_word: `गोली` |
| `5 goli le li` | `5 goli le li` | taken: `le li`; take_verb: `le`, `li`; EXTRA_DOSE: `5 goli`; medicine_word: `goli` |
| `tablet ले ली` | `tablet ले ली` | taken: `ले ली`; take_verb: `ली`, `ले`; medicine_word: `tablet` |
| `गोली li` | `गोली li` | taken: `गोली li`; take_verb: `li`; medicine_word: `गोली` |
| `बिमार हूँ` | `बिमार हूं` | HELP: `बिमार` |
| `कहाँ` | `कहां` | question: `कहां` |
| `कहा` | `कहा` | (nothing) |

Reading the table: `chhoot gayi` is MISSED with **no** HELP; `choot gaya` is HELP and **not** MISSED (limitation, see D11); `tab maine li` and `maine paise le li` still show a taken phrase, **together with** OTHER_TIME / food-other, so Stage 2 must block them; `2goli le li` now shows EXTRA_DOSE; `गोली खा चुके` shows **no** taken phrase. Stage 2 must treat every row with a blocker (neg, question, HELP, UNSURE, EXTRA_DOSE, OTHER_TIME, qualifier, food/other without a medicine word) as **not** a clear "taken".

---

## 7. Decisions needed / ambiguities (**I changed nothing for these**)

D1 (`chot` vs `chhoot gaya`) and D2 (three leaks) are **resolved** in this revision. Full text with options is in the review sheet. Still open:

1. **D3 The extra no-fillers are NOT applied** (main, mai, ab, aaj, beta, beti, मैं, अब, आज, बेटा, बेटी), as you instructed. "main nahi" can mean "I am not"; a false "not taken" could lead to a second dose.
2. **D4 Devanagari `खा चुके` is NOT added.** You asked to add it only after the Hindi reviewer confirms its natural usage; no reviewer has. **Question for the reviewer:** is "गोली खा चुके" / "दवाई खा चुके" natural Hindi for "I have already taken it", or does "चुके" normally point to a plural / respectful subject that would not be the elder's own report? If natural, it is one line plus one test update. Until then the elder is asked again (the safe direction).
3. **D10 Retained spellings** (`che`, `chah`, `andhera cha`, `achha`, `choti`, `chutti`, `pichle`, `pichli`) are my typings. Removing `che`, `chah` or `andhera cha` would be the unsafe direction. A Hindi reader should confirm.
4. **D11 Known limitations** (pinned by tests, listed in section 10).
5. **D5-D9** are unchanged from 1b (`ki`/`ka`/`ke` are everyday words; squeezing merges a few real words; Stage 2 notes; native-reader items; nukta after a vowel sign).

---

## 8. Remaining unverified Hindi phrases (**UNVERIFIED**: no native reader has confirmed them)

- The **"Approved by" line of the sheet is still blank**, and every item the reviewer tagged `[native]` is unconfirmed.
- Typed by me from the sheet's text in revision 1b (the parser could not read them): the four `saas` help phrases, the 14 "not wanting to live" help phrases, the 19 "missed" phrases (`chhoot gaya` ... `मिस हो गई`), the four `maine` no-fillers.
- **My own Latin typings of the number words:** do, teen, chaar, paanch, chhe, **che**, chhah, **chah**, saat, aath, nau, das, dus, dono, both (`che`, `chah` are new in 1c; `che` can also be a Marathi word, but it only counts next to a medicine word).
- **New in 1c, my typings:** `andhera cha`, `achha`, `choti`, `chutti`, `pichle`, `pichli`.
- The Devanagari `तब`, `पैसे`, `पैसा`, `रुपये`, `रुपया` and the Latin `tab`, `paise`, `paisa`, `rupaye`, `rupaya` are exactly as you wrote them in your message; I did not independently check them.
- **`खा चुके`:** pending (D4).
- Marathi: **nothing** in these lists. Marathi stays out until a Marathi-speaking reviewer checks everything (approved decision 1).

---

## 9. Windows verification - **UNVERIFIED** (I cannot run Windows; every step below is untested on Windows)

Your project folder is inside **OneDrive**. That is fine for this stage, but OneDrive can lock files while it syncs. If anything below fails with *PermissionError*, *"being used by another process"* or a strange missing file: right-click the OneDrive icon in the taskbar -> **Pause syncing** -> **2 hours**, run again, and tell me the exact message. (You said you will make a separate copy outside OneDrive before the concurrency stage; Stage 1 does not need it.)

Open **PowerShell** in your project folder (the one that contains `pytest.ini`) and go step by step. Nothing below deletes anything.

1. **Check the starting point:**
   ```powershell
   git status
   ```
2. **Use a branch for Stage 1** so your M3 branch stays untouched. New branch, or the same one if you already made it for an earlier Stage 1 zip:
   ```powershell
   git switch -c claude-m4-stage1
   ```
   (If it says the branch already exists: `git switch claude-m4-stage1`.)
3. **Copy the zip's files into the project folder.** In File Explorer: right-click the zip -> *Extract All* -> choose the project folder (the one with `pytest.ini`); Explorer asks before replacing a file. Or in PowerShell:
   ```powershell
   Expand-Archive -LiteralPath "$HOME\Downloads\dawai-saathi-m4-stage1c.zip" -DestinationPath . -Force
   ```
   (`-Force` replaces, **without asking**, only files that are inside the zip and already exist; PowerShell refuses to replace them without it. It does not touch anything else. If you prefer a prompt for each file, use the Explorer way.)
   - **If you never extracted an earlier Stage 1 zip:** nothing should be replaced. If Windows asks about replacing anything, stop and tell me.
   - **If you already extracted the 1b zip:** Windows will ask about replacing up to **seven** files (`intent.py`, `lexicon.py`, `test_intent_cleaning.py`, `test_lexicon.py`, `test_lexicon_review.py`, and the two `.md` files; `test_lexicon.py` is identical, so it changes nothing). Replace them. **Anything else being replaced means something is wrong: stop and tell me.**
4. **Check the file list:**
   ```powershell
   git status --short
   ```
   Expected (eight lines, order may differ; nothing else):
   ```
   ?? M4_PHRASE_REVIEW.md
   ?? M4_STAGE1_REPORT.md
   ?? app/services/intent.py
   ?? app/services/lexicon.py
   ?? tests/test_intent_cleaning.py
   ?? tests/test_lexicon.py
   ?? tests/test_lexicon_corrections.py
   ?? tests/test_lexicon_review.py
   ```
5. **Activate the environment and run all tests:**
   ```powershell
   .venv\Scripts\Activate.ps1
   pytest
   ```
   Expected last line: **`2256 passed`**. For only the Stage 1 tests:
   ```powershell
   pytest tests\test_intent_cleaning.py tests\test_lexicon.py tests\test_lexicon_review.py tests\test_lexicon_corrections.py
   ```
   Expected: **`1761 passed`**.
6. **Run it both ways for encoding** (the Windows risk for Devanagari):
   ```powershell
   $env:PYTHONUTF8 = "1"
   pytest
   $env:PYTHONUTF8 = "0"
   pytest
   Remove-Item Env:PYTHONUTF8
   ```
   Expected: **`2256 passed`** both times.
7. **Send me these two lines of output:**
   ```powershell
   python -c "import sys, unicodedata; print(sys.version.split()[0], unicodedata.unidata_version)"
   git log -1 --format=%H
   ```
8. **Do not print Devanagari in PowerShell to "look at the lists"**: older consoles show `?` or raise an error even when the file is fine. Open `lexicon.py` or `M4_PHRASE_REVIEW.md` in VS Code instead (UTF-8). The tests are the check.
9. If **any** test fails, do not edit anything: copy the failure text (from the line starting with `FAILED` down to the `E` lines) and send it to me.

Git may show a "LF will be replaced by CRLF" warning on Windows. That is harmless here; the tests do not depend on line endings.

---

## 10. Limitations (please read)

- **Hindi correctness cannot be tested by a computer.** The tests prove the lists are consistent and safe-looking, not that a Hindi speaker agrees with every word.
- **No fuzzy matching, on purpose.** An unlisted misspelling is "not recognised", which means "ask again", never "taken". Typed spellings of other `chh` words that are not listed are simply unrecognised.
- **`chh` limitations (D11):** `choot gaya` (one c-h) reads as `chot gaya` and raises a **help** alert instead of MISSED (over-alert); `chut gaya` is not recognised (asked again). Neither was added as a spelling.
- **Digit-split limitations (D11):** `108mg` raises a help alert; `goli2` (number *after* the word) is split but is not an extra-dose phrase, as `goli 2` never was.
- **`tab` costs:** `BP ki goli tab le li` is found as other time and will be asked again.
- **Stage 1 only finds words.** The blockers `tab` / `तब` and the money words do **nothing** until Stage 2 applies them. Contradictory replies (`nahi, le li`), questions (`kya maine li`), quantities (`do goli le li`) and food/money (`chai le li`, `paise le li`) all still contain a taken phrase. Stage 2 **must** check the blockers first. Tests pin that these facts are visible.
- **Help words over-alert by design.** Known costs: a medicine whose own name contains a help word, `108` / `112` inside a dose or a strength, and `choot gaya`.
- **Cutting at `par`, `ya`, `or`, `and`** can split replies that were not meant as two statements ("table par rakhi hai"). Stage 2 treats statements that disagree as unclear (not built or tested yet).
- **Typed text only.** Voice transcripts and real calls are out of scope for Milestone 4. Typed replies in the dashboard will be labelled "simulated text, not a telephone conversation".
- **Unicode data differs a little between Python versions** (mine: Python 3.12.3, Unicode 15.0.0). Only your Windows run can confirm.

---

## 11. What I need before Stage 2 starts

1. **Your Windows result** from section 9. **I will not start Stage 2 before it arrives.**
2. A **Hindi reader's sign-off** of `M4_PHRASE_REVIEW.md` (about 20-30 minutes), including D3, **D4 (`खा चुके`)** and D10.
3. A **Marathi-speaking reviewer**, only if Marathi should be in Milestone 4. Not blocking Hindi.

## 12. Requirements I am carrying forward (so none is lost)

- Stage 2 rule order: help, question, conflict (negation + taken together), clear not-taken, repeat (before the extra-dose words), other negation, other medicine/time/dose, taken, yes-word alone, everything else asked again. Unsure words and descriptors block "taken". **`tab`/`तब` and the money words must block "taken" there.**
- Before saving any report: re-check elder consent, the reminder's status, and that there is an answered attempt. Never mark taken from an unclear reply. Repeat requests are not saved.
- Corrections are new `caregiver_correction` rows (append-only, no schema change). Help alerts: `help_requested:occurrence:{id}`, created at most once.
- The detail page must ask explicitly whether the elder took **the medicine of that reminder**. Typed text is labelled **simulated**. Notifications stay on the dashboard, "pending", and never imply that a caregiver was contacted.
- Wording is always "Elder reported ...", never "verified". No medical advice. Fictional data only.
- Preserve the database schema, all M3 files and all 495 old tests.
