# Milestone 4, Stage 2 - Report: the intent classifier

**Stage 2 = one pure function, `classify(reply, reminder_text)`, that turns a typed or transcribed reply into one of six labels plus the ID of the rule that decided it.** It uses only Python's standard library and the Stage 1c cleaning and word lists. It does not touch the database, routes, templates, clock, network, any AI model, audio, speech-to-text or text-to-speech, and nothing in the app calls it yet.

Prepared 26 Nov 2026. Fictional data only. **Nothing here has been run on Windows yet** (see section 9). Not committed, not pushed, Stage 3 not started.

---

## 0. Read this first: three things that need your decision

**A. Some replies are wrongly labelled `reported_taken`, and the lexicon is the reason (I did not touch `lexicon.py`).** These are real outputs of the final code with the reminder "BP wali dawa":

| Reply | Output | Why |
|---|---|---|
| `maine ni le li` | `reported_taken` (R8) | "ni" is not in the lexicon's negation list, so the classifier cannot see a "no" |
| `dadi ne le li` | `reported_taken` (R8) | the lexicon has no way to tell whose pill it was |
| `papa ne goli le li` | `reported_taken` (R8) | same |
| `sugar goli le li` | `reported_taken` (R8) | "sugar" is not a listed medicine name and has no "wali/ki" in front of it, so it is not seen as a *different* medicine ("sugar wali le li" is correctly R7) |
| `le li` | `reported_taken` (R8) | a bare taking phrase is accepted, because the plan says "Le li" may be taken |

The lexicon says "a spelling that is not listed is not recognised, and not recognised always means ask again, never taken." That holds when the **taking** phrase is unrecognised. It does **not** hold when an unrecognised word *next to* a recognised taking phrase changes the meaning. The classifier cannot fix this without word lists that live in the lexicon (more negation spellings, a list of other people, a list of medicine names). The assignment says to stop and report instead of changing the lexicon, so I report it here and finished the stage, because **no required behaviour is blocked** (every behaviour in section 5 passes). Whatever you decide, the dashboard should keep showing the raw reply next to "Elder reported taking it", because the label is a rule-based reading, not a fact.

Options (your call, I recommend 2 plus 1):
1. Accept for the demo; keep showing the raw reply and the rule ID in the dashboard.
2. A Stage 1d lexicon change (reviewed by a native Hindi reader): more negation spellings (`ni`, `nai`, `nhi`...), a short list of other-person words (`dadi`, `papa`, `didi`...), common medicine names. I can then add the matching rule use in a small Stage 2b.
3. Treat a taking phrase with no medicine word and no "maine" as `unclear` (asks again). I did not do this: the plan explicitly lets "Le li" be taken.

**B. Where the lexicon comment and the approved ladder disagree, I followed the ladder.**
- `bhool gaya li ya nahi`, `pata nahi li ya nahi`, `li ya nahi` give `unknown` (R2, a question) - the lexicon's comment says they should be `unclear`. R2 sits above everything in the approved order.
- A repeat request typed with a question mark (`dobara batao?`, `samajh nahi aaya?`) gives `unknown` (R2), not `repeat_request` (R5), for the same reason. Typed without "?" it is `repeat_request`. If you want repeat requests with "?" to stay repeat requests, that needs a rule change, so I did not do it.

**C. Reviewer notes I did NOT implement (not in the approved rule list).** `subah ki dawai le li` with a reminder "subah ki BP dawa" is `unclear` (R7: "subah" is an other-time word even when it is this reminder's own slot) and `good morning dawai le li` is `unclear` (R7). Both ask again, which is the safe direction. Letting the reminder's own slot through, or ignoring a greeting, needs a decision from you.

---

## 1. Result

| | |
|---|---|
| Starting commit | `30aa730` (M4 Stage 1c, Windows-verified by you: 2,256 tests) |
| Branch | `claude-m4-stage2-classifier`, created from exactly `30aa730` (not `main`, not M2, not the old M3 branch) |
| Python / OS where I ran everything | Python 3.13.18, Linux 6.18 x86_64, `unicodedata` 15.1.0. **Windows: UNVERIFIED** |
| Complete suite | **5,892 passed, 0 failed** = 2,256 existing + 1,839 in `tests/test_intent.py` + 1,797 in `tests/test_lexicon_safety.py` |
| Mutation tests | **100 defects put in on purpose: 95 killed, 5 survived** (the survivors are one control and equivalent changes; see section 4) |
| `lexicon.py` | **unchanged** (SHA-256 below) |
| M1, M2, M3 files, models, schemas, routes, templates, README, `requirements.txt` | **untouched** (47 of 48 tracked files have the same SHA-256 as at `30aa730`; the one that differs is `intent.py`) |
| Commit / push | **not done** |

---

## 2. Changed-file list (exactly what is in the ZIP)

| File | Status | What it is |
|---|---|---|
| `app/services/intent.py` | **modified** | Stage 1c code unchanged (only the opening docstring was reworded); the Stage 2 classifier is appended (the file is now 780 lines, plain ASCII). The only new import is `MappingProxyType` from `types`. |
| `tests/test_intent.py` | **new** | 1,839 tests: rule ladder, phrase table, every plan example, Unicode forms, purity, speed |
| `tests/test_lexicon_safety.py` | **new** | 1,797 tests: every lexicon entry used in a real sentence, blocker x taking-phrase combinations, 30,000 random replies |
| `M4_STAGE2_REPORT.md` | **new** | this file |

SHA-256 of the final files:

```
app/services/intent.py            506a6b0bb1ae71478370f152c853f5895426a7992c501f62a8ebf142ef761732
app/services/lexicon.py           315451f24b851fc69e50b6340e50a2549f08931e8c1be3971284b9f908436fc2   (unchanged, same as at 30aa730)
tests/test_intent.py              d4f609dc57c3d382824c657e40233b54d121d6a339032515899cc0f3f69bf438
tests/test_lexicon_safety.py      498a46ba5f636bc57d7a8296fadc249c6b9295d9ae68492e7134b8da493d04e5
```

---

## 3. How the classifier works

```python
from app.services.intent import classify

result = classify("Haan, le li", "BP wali dawa")
result.label      # "reported_taken"
result.rule_id    # "R8_taken"
```

- `classify(text, reminder_text=None)` returns a frozen `Classification(label, rule_id)`. The reminder text is **data**: it is only used to see whether a reply names *this* reminder's medicine or a different one. No reminder (or an empty one) means any reply that names a medicine is asked again (R7), never accepted.
- Text that is not a string raises `TypeError`; it is never guessed. Every string, however odd, returns an answer; nothing else raises.
- Constants: `INTENT_LABELS` (the six labels), `RULES` (the ten rules in order), `RULE_IDS`, `RULE_LABELS` (read-only; the one place that pairs a rule with its label).

The six labels: `reported_taken`, `reported_not_taken`, `help_requested`, `unclear`, `unknown`, `repeat_request`. Stage 2 only labels; what Stage 3 saves for each label is not decided here.

**The approved ten-rule ladder, first match wins (order not changed):**

| # | Rule ID | Label | Fires when |
|---|---|---|---|
| 1 | `R1_help` | `help_requested` | any help word anywhere in the reply (even "madad nahi chahiye") |
| 2 | `R2_question` | `unknown` | a "?" or a question word anywhere in the reply |
| 3 | `R3_conflict` | `unclear` | the reply says taken and not-taken at once ("Le li, nahi li", "haan, nahi") |
| 4 | `R4_not_taken` | `reported_not_taken` | a clear "not taken" statement with no doubt, extra dose or repeat request around it ("Abhi nahi") |
| 5 | `R5_repeat` | `repeat_request` | a repeat request ("Samajh nahi aaya", "Dobara batao") |
| 6 | `R6_negation_other` | `unclear` | a negation or "forgot/missed" that is not a clear not-taken answer |
| 7 | `R7_other_time_or_dose` | `unclear` | another day or time (kal), a future word, a described pill, another medicine, food or money next to a bare taking phrase, a doubt (shayad), or an extra dose |
| 8 | `R8_taken` | `reported_taken` | a taking phrase, and nothing above fired |
| 9 | `R9_ambiguous_yes` | `unclear` | only yes-words ("haan", "ji", "ok", repeated or stretched) |
| 10 | `R10_no_match` | `unknown` | nothing recognised (or empty) |

Only R8 can ever give `reported_taken`; only R1 can give `help_requested`; only R5 can give `repeat_request` (all three are tested).

How a reply is read (all from the Stage 1c cleaning and word lists): help, question, doubt and extra-dose words are searched in the **whole reply** first, so a comma or "aur" inside a phrase does not hide it. The reply is then cut into statements at `aur / par / lekin / but / and` and punctuation, each statement is described separately (taken, negated, forgot, other medicine...), and the statements are combined by the ladder. Statements that disagree give R3. The repeat phrase "samajh nahi aaya" is masked first so its "nahi" is not counted as a negation. A food or activity word blocks only a *bare* taking phrase ("Chai le li" is not taken; "Khane ke baad goli le li" still is, because the medicine is named). `ki / ka / ke / ke liye` count as a medicine qualifier only when a medicine word follows. Python's `\w` is never used in the code (it mishandles Devanagari marks), and there are no regular expressions at all.

---

## 4. Mutation tests (break the code on purpose, check the tests notice)

**Method.** The mutations were made in a **separate copy** of the working tree, never in the working copy. For each one the harness changed one thing in the copy's `intent.py` (exact text replaced, with a check that the change really applied), ran `tests/test_intent.py` and `tests/test_lexicon_safety.py` with stop-at-first-failure, and restored the file, even if interrupted. At the end it checked by SHA-256 that the copy was restored byte for byte and that the real `intent.py` and `lexicon.py` had the same hashes before and after (both true). Nothing mutated is in the ZIP.

**Result: 100 mutations, 95 killed (at least one test failed), 5 survived.** The three you required:

| Required | Mutation | Result |
|---|---|---|
| swap R4 and R8 | L01 | killed |
| remove or bypass a higher-priority blocker | B06, B10, B11-B20 (conflict, other-negation, future, other-day, another medicine, food, doubt, extra dose, whole R7) | all killed |
| make a question or help blocker be ignored | B01 (help), B03 (question mark), B04 (question words), B05 (whole R2) | all killed |

**The survivors, and why I trust them** (each was compared with the original on 40,000 generated replies; "0 differ" means identical rule IDs for every one):

- **L00** is a *control*: it moves some set-up lines without changing behaviour, so it must survive. It shows the harness does not just kill everything.
- **L05** (swap R4 and R5) and **L09** (swap R8 and R9) are *equivalent*: R4 already steps aside when a repeat request is present, and no reply can be both a taking statement and "only yes-words".
- **C06** and **C08** are *redundant guards* in the conflict check: the same case is already caught one step earlier, so removing the second guard changes nothing. I left them in as defence in depth.

**What the mutations taught me (a first run of the same 100 found 7 gaps in my own tests; I added tests for each and re-ran everything on the final files).** The gaps were: help phrases split by a comma were not checked exhaustively; "haan, mausam" was not pinned as R10; "nahi li bhool gaya" in one statement was not pinned as R4; a yes-word inside a longer statement next to a plain "nahi" was not pinned; module-level state was not checked; a slow list search was not caught by the timing tests (now a machine-independent "classify costs about as much as cleaning" test); and the reminder's everyday words (`ki`, `goli`) being treated as medicine names was not pinned.

Full table (the "first test that failed" is just the first one pytest met):

| ID | Defect put into `intent.py` | Result | First test that failed (`intent` = test_intent.py, `safety` = test_lexicon_safety.py) |
|---|---|---|---|
| L01 | REQUIRED: swap R4 (not taken) and R8 (taken) | killed | `intent: test_phrase_table_row` |
| L02 | swap R1 (help) and R2 (question) | killed | `intent: test_help_words_always_give_help_requested` |
| L00 | (control) hoisting the setup lines in front of R1 changes nothing | **survived** (0 of 40,000 generated replies differ) | - |
| L03 | swap R2 (question) and R3 (conflict) | killed | `intent: test_a_question_is_unknown_never_a_report` |
| L04 | swap R3 (conflict) and R4 (not taken) | killed | `intent: test_phrase_table_row` |
| L05 | swap R4 (not taken) and R5 (repeat) | **survived** (0 of 40,000 generated replies differ) | - |
| L06 | swap R5 (repeat) and R6 (other negation) | killed | `intent: test_a_reply_with_a_repeat_request_is_never_saved_as_not_taken` |
| L07 | swap R6 (other negation) and R7 (other time or dose) | killed | `intent: test_phrase_table_row` |
| L08 | swap R7 (other time or dose) and R8 (taken) | killed | `intent: test_phrase_table_row` |
| L09 | swap R8 (taken) and R9 (ambiguous yes) | **survived** (0 of 40,000 generated replies differ) | - |
| L10 | swap R3 (conflict) and R8 (taken): taken decided before the conflict check | killed | `intent: test_phrase_table_row` |
| L11 | swap R2 (question) and R8 (taken): a question can be taken | killed | `intent: test_phrase_table_row` |
| L12 | swap R1 (help) and R8 (taken): help can lose to taken | killed | `intent: test_phrase_table_row` |
| L13 | swap R6 (other negation) and R8 (taken) | killed | `intent: test_phrase_table_row` |
| L14 | swap R1 (help) and R4 (not taken) | killed | `intent: test_phrase_table_row` |
| L15 | swap R2 (question) and R5 (repeat) | killed | `intent: test_a_question_is_unknown_never_a_report` |
| T01 | R4 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T02 | R8 gives reported_not_taken | killed | `intent: test_phrase_table_row` |
| T03 | R9 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T04 | R10 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T05 | R6 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T06 | R2 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T07 | R1 gives unclear | killed | `intent: test_phrase_table_row` |
| T08 | R5 gives unclear | killed | `intent: test_phrase_table_row` |
| T09 | R3 gives reported_not_taken | killed | `intent: test_phrase_table_row` |
| T10 | R7 gives reported_taken | killed | `intent: test_phrase_table_row` |
| T11 | R10 gives unclear (unknown is the label for noise) | killed | `intent: test_phrase_table_row` |
| T12 | the fall-through returns R8 instead of R10 | killed | `intent: test_phrase_table_row` |
| B01 | REQUIRED: the help blocker (R1) is ignored | killed | `intent: test_phrase_table_row` |
| B02 | help is searched clause by clause, not in the whole reply | killed | `intent: test_every_multiword_help_entry_is_found_even_when_a_clause_break_sits_inside_it` |
| B03 | REQUIRED: the question mark is ignored | killed | `intent: test_a_question_is_unknown_never_a_report` |
| B04 | REQUIRED: the question WORDS are ignored | killed | `intent: test_a_question_is_unknown_never_a_report` |
| B05 | REQUIRED: the whole question blocker (R2) is ignored | killed | `intent: test_phrase_table_row` |
| B06 | the conflict blocker (R3) is bypassed | killed | `intent: test_phrase_table_row` |
| B07 | the unsure guard of R4 is removed | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| B08 | the extra-dose guard of R4 is removed | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| B09 | the repeat guard of R4 is removed | killed | `intent: test_a_reply_with_a_repeat_request_is_never_saved_as_not_taken` |
| B10 | the other-negation blocker (R6) is bypassed | killed | `intent: test_phrase_table_row` |
| B11 | REQUIRED: future words no longer block taken | killed | `intent: test_phrase_table_row` |
| B12 | REQUIRED: another-day/time words no longer block taken | killed | `intent: test_phrase_table_row` |
| B13 | a described pill (colour, size) no longer blocks taken | killed | `intent: test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear` |
| B14 | REQUIRED: another medicine no longer blocks taken | killed | `intent: test_phrase_table_row` |
| B15 | food/money next to a bare taking phrase no longer blocks taken | killed | `intent: test_phrase_table_row` |
| B16 | unsure words no longer block taken (R7) | killed | `intent: test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear` |
| B17 | extra-dose words no longer block taken (R7) | killed | `intent: test_a_repeat_request_is_checked_before_the_extra_dose_words` |
| B18 | the whole R7 blocker is bypassed | killed | `intent: test_phrase_table_row` |
| B19 | unsure is never detected | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| B20 | extra-dose is never detected | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| B21 | unsure is searched in the FIRST clause only (not the whole reply) | killed | `intent: test_help_question_unsure_and_extra_dose_are_searched_in_the_whole_reply_before_splitting` |
| B22 | extra-dose is searched in the FIRST clause only (not the whole reply) | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| B23 | repeat is searched in the FIRST clause only | killed | `intent: test_the_negation_of_a_repeat_request_is_not_counted_as_a_negation` |
| B24 | question words are searched clause by clause | killed | `intent: test_a_question_is_unknown_never_a_report` |
| K01 | a bare take verb ('maine li') counts as taken | killed | `intent: test_food_in_a_statement_without_a_taking_phrase_does_not_stop_another_statement` |
| K02 | R9 needs only ONE yes-only clause ('haan, mausam') | killed | `intent: test_a_yes_word_next_to_an_unrelated_statement_is_not_an_ambiguous_yes` |
| K03 | a clause with no yes-word at all counts as yes-only | killed | `safety: test_the_other_labels_also_need_their_words_for_30000_random_replies` |
| K04 | a yes-word counts as taken (bare 'haan' is taken) | killed | `intent: test_phrase_table_row` |
| K05 | an unrecognised reply is 'taken' (R10 -> R8) | killed | `intent: test_phrase_table_row` |
| K06 | the 'taken' fact ignores all negations (any taken phrase counts) | killed | `intent: test_phrase_table_row` |
| K07 | a taken phrase counts even when a negation sits right before it | killed | `intent: test_conflicting_statements_are_unclear` |
| C01 | same statement 'le li nahi li' is not a conflict | killed | `intent: test_conflicting_statements_are_unclear` |
| C02 | 'bhool gaya li' (forgot + take verb) is not a conflict | killed | `intent: test_conflicting_statements_are_unclear` |
| C03 | taken in one clause and not taken in another is not a conflict | killed | `intent: test_phrase_table_row` |
| C04 | 'haan, nahi' (strong yes + plain no) is not a conflict | killed | `intent: test_conflicting_statements_are_unclear` |
| C05 | forgot + take verb is a conflict even with a negation ('nahi li, bhool gaya') | killed | `intent: test_a_negation_and_a_forgot_phrase_in_one_statement_agree_on_not_taken` |
| C06 | a negated taken clause counts as 'taken' in the cross-clause check | **survived** (0 of 40,000 generated replies differ) | - |
| C07 | forgot/missed no longer count as 'not taken' in the cross-clause check | killed | `intent: test_conflicting_statements_are_unclear` |
| C08 | a conflict inside ONE clause is also reported for a single not-taken clause (len > 1 check dropped) | **survived** (0 of 40,000 generated replies differ) | - |
| N01 | a bare 'nahi' is no longer a clear not-taken | killed | `intent: test_phrase_table_row` |
| N02 | 'kal nahi li' (other words) is still R4: the stop-words check is gone | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N03 | 'nahi li' (negation + take verb) is no longer a clear not-taken | killed | `intent: test_phrase_table_row` |
| N04 | 'bhool gaya' is no longer a clear not-taken | killed | `intent: test_phrase_table_row` |
| N05 | 'chhoot gaya' needs no medicine word (R4 for any 'missed') | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N06 | R4 stop-words: future is no longer a stop-word | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N07 | R4 stop-words: another-day words are no longer stop-words | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N08 | R4 stop-words: described pill is no longer a stop-word | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N09 | R4 stop-words: another medicine is no longer a stop-word | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| N10 | R4 stop-words: food/money is no longer a stop-word | killed | `intent: test_a_not_taken_that_is_about_something_else_is_not_recorded_as_not_taken` |
| F01 | the 'nahi' of 'samajh nahi aaya' is still counted as a negation (repeat masking removed) | killed | `intent: test_the_negation_of_a_repeat_request_is_not_counted_as_a_negation` |
| F02 | ke/ka/ki always name a medicine ('khane ke baad goli le li' is another medicine) | killed | `intent: test_phrase_table_row` |
| F03 | ke/ka/ki never name a medicine ('sugar ki goli le li' is accepted) | killed | `intent: test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear` |
| F04 | 'sugar wali' is never another medicine | killed | `intent: test_phrase_table_row` |
| F05 | 'wali le li' (no name before) is not another medicine | killed | `intent: test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear` |
| F06 | the reminder's own words are not recognised ('BP wali' on the BP reminder is blocked) | killed | `intent: test_phrase_table_row` |
| F07 | ANY name is accepted as the reminder's ('sugar wali' on the BP reminder is taken) | killed | `intent: test_phrase_table_row` |
| F08 | the reminder text is ignored (no reminder names) | killed | `intent: test_phrase_table_row` |
| F09 | the reminder's generic words are not removed (a reminder 'dawa' accepts 'dawa wali') | killed | `intent: test_the_everyday_words_of_the_reminder_are_not_medicine_names` |
| F10 | 'qualified' is never set (a missed 'chhoot gaya' needs no medicine word at all) | killed | `intent: test_a_clear_not_taken_is_reported_not_taken` |
| F11 | a plain-no clause may hold any word ('nahi pata' is a plain no) | killed | `intent: test_a_yes_next_to_a_clear_answer_does_not_cancel_it` |
| F12 | a yes-strong clause may hold any word ('haan mausam') | killed | `intent: test_a_yes_word_inside_a_longer_statement_does_not_conflict_with_a_plain_no` |
| F13 | the medicine-word exemption of the food blocker is gone | killed | `intent: test_phrase_table_row` |
| P01 | classify() reads the clock | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P02 | classify() uses a random number | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P03 | the module imports the database library | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P04 | the module imports a network library | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P05 | the module imports the regular-expression library | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P06 | the module imports the datetime library | killed | `intent: test_intent_py_imports_only_the_standard_library_and_the_word_lists` |
| P07 | classify() keeps state between calls (a module-level list) | killed | `intent: test_classify_keeps_no_state_between_calls` |
| P08 | a non-text reminder is no longer refused with a TypeError | killed | `intent: test_a_reminder_that_is_not_text_or_none_is_refused` |
| P09 | a slow search: every phrase of a list is compared at every word | killed | `intent: test_classifying_costs_about_as_much_as_cleaning_the_text` |
| P10 | classify() is quadratic in the number of words (every clause is re-described for every clause) | killed | `intent: test_phrase_table_row` |

---

## 5. The behaviours you required, with real output

All of these are tests, and the table below is the actual output of the final code (reminder "BP wali dawa"):

| Reply | Label | Rule |
|---|---|---|
| `haan` / `Haan` / `ok` | `unclear` | R9 (a bare yes is never taken) |
| `Haan, le li` | `reported_taken` | R8 |
| `Le li, nahi li` | `unclear` | R3 |
| `Maine BP wali goli li kya?` | `unknown` | R2 (a question is never taken) |
| `Kal le li` | `unclear` | R7 (not today's dose) |
| `Abhi nahi` | `reported_not_taken` | R4 |
| `Samajh nahi aaya` / `Mujhe samajh nahi aaya` / `Dobara batao` | `repeat_request` | R5 (not a "not taken") |
| `madad nahi chahiye` | `help_requested` | R1 (help wins even when negated) |
| `le li par abhi chakkar aa raha hai` | `help_requested` | R1 |
| `Chai le li` | `unclear` | R7 (food word, bare phrase) |
| `Khane ke baad goli le li` | `reported_taken` | R8 (medicine named) |
| `BP wali le li` | `reported_taken` | R8 (this reminder's medicine) |
| `sugar wali le li` | `unclear` | R7 (a different medicine) |
| `Bhool gaya` | `reported_not_taken` | R4 |
| `Shayad le li` / `do goli le li` | `unclear` | R7 |
| `😀` / empty | `unknown` | R10 |

---

## 6. Known limitations and unverified cases (exact outputs, reminder "BP wali dawa")

**Wrongly `reported_taken` (UNSAFE direction):** see section 0, A. Nothing else I found gives `reported_taken` wrongly.

**Safe but not ideal (the reply is asked again, or escalated, instead of recorded):**

| Reply | Output | Note |
|---|---|---|
| `goli nahi khayi`, `dawai nahi khayi` | `unclear` R6 | "khayi" is not a listed take verb, so no clear not-taken |
| `I took it with water`, `took my tablet` | `unclear` R7 / `unknown` R10 | English phrases the lexicon does not list |
| `maine pani pee li` | `unknown` R10 | not a medicine statement |
| `dawai lena bhool gaya` | `unclear` R3 | the lexicon note asks again for "forgot to take" |
| `bhool gaya li` | `unclear` R3 | forgot + take verb with no negation |
| `haan nahi` (no comma) | `unclear` R6 | with a comma it is `unclear` R3; same label |
| `chhoot gaya` | `unclear` R6 | a missed dose with no medicine word is not a clear not-taken; `dawai chhoot gayi` is `reported_not_taken` R4 |
| `shayad le li`, `peeli goli le li`, `pata nahi` | `unclear` R7 / R6 | R7 also holds doubt and described-pill words |
| `nahi samajh aaya dobara batao`, `dobara batao abhi nahi` | `repeat_request` R5 | a repeat request beats "nahi"; R4 steps aside when a repeat request is present |
| no reminder: `sugar wali dawai le li`, `BP wali dawai le li` | `unclear` R7 | any named medicine is asked again with no reminder; `dawai le li` stays `reported_taken` |
| `108mg` | `help_requested` R1 | a Stage 1c limit (a digit run next to "mg" matches a help entry) |
| `choot gaya` | `help_requested` R1 | "choot" (injury) is a help word; as a typo for "chhoot" it escalates (safe direction) |
| `BP ki goli tab le li` | `unclear` R7 | "tab" (then) is an other-time word |

**Choices I made where the plan was silent** (all give the same label `unclear` or are fail-safe; none changes the approved order):
- R3 also covers the same statement saying both ("le li nahi li"), forgot/missed together with a take verb, and a strong yes next to a plain no.
- R6 also receives "forgot/missed" statements that are not a clear not-taken; R7 also receives doubt (`unsure`), described-pill and extra-dose words.
- R4 is skipped when the reply also has a doubt, an extra dose or a repeat request, so `Abhi nahi, shayad` gives `unclear` (R6) and `nahi li, do goli` gives `unclear` (R6): they are not recorded as a firm "not taken".

**Not verified:** Hindi/English phrases have still not been read by a native speaker (as in Stage 1c); **Marathi is not included** and stays blocked until a Marathi reviewer approves it; everything on Windows.

---

## 7. Tests executed (Linux, Python 3.13.18)

| Run | Result |
|---|---|
| 1. complete suite, default | `5892 passed in 37.49s` |
| 2. complete suite, `PYTHONUTF8=1` and `python -W error` (any warning fails) | `5892 passed in 34.91s` |
| 3. complete suite, `PYTHONUTF8=0`, C locale (`LC_ALL=C`) | `5892 passed in 34.74s` |
| 4. complete suite, test files in reverse order | `5892 passed in 34.59s` |
| 5. M1-M3 test files alone (the old 495 baseline) | `495 passed in 11.60s` |
| 6. Stage 1c test files alone | `1761 passed in 2.05s` |
| 7. the two new Stage 2 files alone | `3636 passed in 20.70s` |
| 8. `pyflakes` on the three Stage 2 files | `no warnings` |
| 9. `intent.py` is plain ASCII | `0 non-ASCII lines` |

How your nine required test groups map to the files:

| # | Group | Where |
|---|---|---|
| 1 | table-driven phrase examples from the plan | `test_intent.py`: `PHRASE_TABLE` rows (`test_phrase_table_row`, `test_a_table_row_gives_the_same_answer_however_it_is_typed`, `test_every_rule_of_the_ladder_is_used_by_the_phrase_table`) |
| 2 | ambiguous affirmatives alone / repeated / with fillers | `test_a_yes_word_alone_is_unclear_never_a_report`, `..._repeated_stretched_or_punctuated...`, `test_a_yes_with_fillers_or_stretching_is_unclear`, `test_a_bare_haan_is_never_reported_taken_in_any_spelling_or_reminder`; safety file: `test_every_yes_word_alone_is_unclear_never_taken` |
| 3 | conflicting clauses | `test_conflicting_statements_are_unclear`, `test_a_clause_break_between_a_taken_and_a_not_taken_statement_gives_a_conflict`, `test_the_two_statements_of_a_conflict_are_never_recorded_as_either_answer` |
| 4 | questions, negations, missed doses, repeat requests, future statements, different medicines | `test_a_question_is_unknown_never_a_report`, `test_a_negation_that_is_not_a_clear_answer_is_unclear`, `test_a_missed_dose_counts_only_next_to_a_medicine_word_or_a_qualifier`, `test_a_repeat_request_is_repeat_request`, `test_a_reply_about_another_time_dose_food_medicine_or_a_doubt_is_unclear`, `test_a_reply_that_names_another_medicine_is_not_accepted_for_this_reminder` |
| 5 | food / activity blockers and extra dose | `test_food_blocks_a_bare_taking_phrase_but_not_one_that_names_the_medicine`; safety file: three food tests x 89 words, `test_no_extra_dose_phrase_lets_a_taking_phrase_become_reported_taken` |
| 6 | Unicode (NFC/NFD/NFKC, punctuation, spaces, Devanagari digits, ZWJ, nukta/candrabindu, mixed Hindi/English) | the 754 invariance rows (`test_a_table_row_gives_the_same_answer_however_it_is_typed`), `test_devanagari_digits_are_ordinary_digits`, `test_a_zero_width_joiner_inside_or_beside_a_word_changes_nothing`, `test_nukta_and_candrabindu_variants_give_the_same_answer`, `test_full_width_letters_and_punctuation_are_ordinary_letters`, `test_mixed_hindi_and_english_in_one_reply` |
| 7 | safety property: taken is impossible with a higher-priority blocker | safety file: `test_reported_taken_is_impossible_for_30000_random_replies_with_a_blocker`, `test_no_word_of_a_blocking_list_lets_a_taking_phrase_become_reported_taken`, `test_every_taking_phrase_is_stopped_by_a_negation_a_question_and_a_day`; `test_only_rule_8_can_produce_reported_taken` |
| 8 | every approved lexicon entry is used in a meaningful sentence | safety file: `test_every_approved_entry_is_used_in_a_sentence_that_the_classifier_answers_as_expected`, `test_the_number_of_entries_exercised_is_the_number_in_the_lexicon` (all 3,062 entries), `test_every_list_of_the_lexicon_has_a_frame` |
| 9 | 5,000-character performance | `test_a_5000_character_reply_is_classified_quickly` (23 shapes, each under 1 s; real time is 2 to 14 ms), `test_classifying_costs_about_as_much_as_cleaning_the_text`, linear-growth test |

Purity is tested too: an AST check that `intent.py` imports only the standard library and the word lists, imports none of the 38 modules for the database, network, clock, randomness, files or processes that I listed, and calls no `open`, `eval`, `exec` and similar; plus a check that it keeps no state between calls.

---

## 8. Problems found and fixed in this stage

- My first version treated `le li nahi li` (taken and not-taken in one statement) as a plain "not taken". It is now a conflict (R3); `nahi le li` and `i havent taken it` stay R4.
- A tool-layer quirk turned `\u` escapes into real characters inside `intent.py`; I rewrote those constants with `chr()` so the file is plain ASCII again.
- Several of my own test expectations were wrong while the classifier was right (for example `took my tablet` is not a listed phrase, and the lexicon has 3,062 entries, not more than 4,000). I fixed the tests only after checking the classifier's answer was the safe one. No classifier safety bug was found by the tests; the mutation run found gaps in the tests, not in the code.

---

## 9. Windows verification - **UNVERIFIED** (I cannot run Windows; every step below is untested on Windows)

Your project folder is inside **OneDrive**. If anything fails with *PermissionError* or *"being used by another process"*, right-click the folder in File Explorer and choose *Always keep on this device*, wait for the sync to finish, and try again. Open **PowerShell** in your project folder (the one that contains `pytest.ini`). Nothing below deletes anything, and your database file is not touched.

1. **Check the starting point:**
   ```powershell
   git status
   git log -1 --format=%h
   ```
   Expected: clean, and `30aa730`.
2. **Create the Stage 2 branch from that exact commit:**
   ```powershell
   git switch -c claude-m4-stage2-classifier 30aa730
   ```
   (If it says the branch already exists: `git switch claude-m4-stage2-classifier`.)
3. **Copy the ZIP's files into the project folder:**
   ```powershell
   Expand-Archive -LiteralPath "$HOME\Downloads\dawai-saathi-m4-stage2.zip" -DestinationPath . -Force
   ```
   `-Force` replaces, without asking, only the files inside the ZIP that already exist: that is **one** file, `app\services\intent.py`. Or use File Explorer (*Extract All*), which asks before replacing.
4. **Check the file list:**
   ```powershell
   git status --short
   ```
   Expected (four lines, order may differ; nothing else):
   ```
    M app/services/intent.py
   ?? M4_STAGE2_REPORT.md
   ?? tests/test_intent.py
   ?? tests/test_lexicon_safety.py
   ```
   And confirm the lexicon was not touched (this must print nothing):
   ```powershell
   git diff --stat -- app/services/lexicon.py
   ```
5. **Activate the environment and run all tests:**
   ```powershell
   .venv\Scripts\Activate.ps1
   pytest
   ```
   Expected last line: **`5892 passed`**. Only the new tests: `pytest tests\test_intent.py tests\test_lexicon_safety.py` expects **`3636 passed`**.
6. **Run it both ways for encoding:**
   ```powershell
   $env:PYTHONUTF8 = "1"
   pytest
   $env:PYTHONUTF8 = "0"
   pytest
   Remove-Item Env:PYTHONUTF8
   ```
   Expected: **`5892 passed`** both times.
7. **Send me these two lines of output:**
   ```powershell
   python -c "import sys, unicodedata; print(sys.version.split()[0], unicodedata.unidata_version)"
   git log -1 --format=%H
   ```
8. Do not print Devanagari in PowerShell to look at things; open files in VS Code instead. If **any** test fails, do not edit anything: copy the failure text (from the line starting with `FAILED` down to the `E` lines) and send it to me. Two timing tests exist (`..._classified_quickly`); on a very slow or busy machine one could fail for speed alone - re-run it once before reporting.

Git may print "LF will be replaced by CRLF" on Windows. That is harmless here. (If you compare SHA-256 values with the ones above on Windows, line-ending conversion can change them; `git diff --stat` in step 4 is the reliable check.)

---

## 10. What I did not do

I did not change `lexicon.py` or any M1, M2 or M3 file, model, schema, route, template, README or dependency; did not add Marathi, the excluded "no" fillers, or Devanagari `खा चुके`; did not add fuzzy matching; did not commit or push; and did not start Stage 3. I am stopping here until you have verified on Windows and decided section 0.

## 11. What I need before Stage 3

1. Windows results from section 9 (the two version lines and the `5892 passed` lines).
2. Your decision on section 0, A (options 1, 2, 3) and B/C (any rule change you want).
3. Confirmation of what Stage 3 saves for each of the six labels (especially `unknown` and `repeat_request`; the earlier approval is that repeat requests are not saved).
