"""Tests for app/services/reply_text.py  (Revision 2).

All tests are pure Python: no database, no network, no FastAPI client.
Each test is independent and can run in any order.

Coverage checklist (from the M4 Stage 4A task specification + review fixes):
  1.  Every required situation has an English response.
  2.  Every required situation has a Hindi response.
  3.  Help response mentions 112 in both languages.
  4.  Help response does not claim caregiver was contacted (EN + HI).
  5.  Taken response describes a report, not a verified fact.
  6.  Not-taken response gives no dosing advice.
  7.  Clarification response shows two expected answers (precise assertions).
  8.  Repeat response does not claim a report was saved.
  9.  Unclear response does not assume taken or not-taken.
  10. Marathi uses approved fallback.
  11. Unsupported situations and language codes behave safely and predictably.
  12. Language-code normalisation (strip, lower-case, non-string).
  +   Wording safety: prohibited advice words absent from all EN replies.
  +   Fix A: unknown-situation fallback is language-appropriate (not English for HI).
  +   Fix B: Hindi caregiver-contact test checks meaningful Hindi text properties.
  +   Fix C: needs_clarification == repeat_request is intentional; documented by test.
  +   Fix D: clarification assertions use precise positive-cue strings.
  +   Fix E: None language input handled safely.
  +   Fix F: Hindi safety coverage — no English medical-advice words in Hindi replies.
"""

from __future__ import annotations

import pytest

from app.services.reply_text import (
    HELP_REQUESTED,
    NEEDS_CLARIFICATION,
    REPORTED_NOT_TAKEN,
    REPORTED_TAKEN,
    REPEAT_REQUEST,
    SITUATIONS,
    UNCLEAR,
    _UNSUPPORTED_SITUATION_FALLBACK_EN,
    _UNSUPPORTED_SITUATION_FALLBACK_HI,
    get_reply_text,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _en(situation: str) -> str:
    return get_reply_text("en", situation)


def _hi(situation: str) -> str:
    return get_reply_text("hi", situation)


# ---------------------------------------------------------------------------
# 1. Every required situation has a non-empty English response.
# ---------------------------------------------------------------------------

class TestAllSituationsHaveEnReply:
    """Every required situation maps to a non-empty English string."""

    @pytest.mark.parametrize("situation", sorted(SITUATIONS))
    def test_en_reply_is_nonempty_string(self, situation: str) -> None:
        reply = _en(situation)
        assert isinstance(reply, str), f"English reply for {situation!r} is not a str"
        assert reply.strip(), f"English reply for {situation!r} is empty or blank"


# ---------------------------------------------------------------------------
# 2. Every required situation has a non-empty Hindi response.
# ---------------------------------------------------------------------------

class TestAllSituationsHaveHiReply:
    """Every required situation maps to a non-empty Hindi string."""

    @pytest.mark.parametrize("situation", sorted(SITUATIONS))
    def test_hi_reply_is_nonempty_string(self, situation: str) -> None:
        reply = _hi(situation)
        assert isinstance(reply, str), f"Hindi reply for {situation!r} is not a str"
        assert reply.strip(), f"Hindi reply for {situation!r} is empty or blank"


# ---------------------------------------------------------------------------
# 3. Help response mentions 112 in both languages.
# ---------------------------------------------------------------------------

class TestHelpMentions112:
    def test_help_mentions_112_en(self) -> None:
        reply = _en(HELP_REQUESTED)
        assert "112" in reply, (
            f"English help reply must contain '112'. Got: {reply!r}"
        )

    def test_help_mentions_112_hi(self) -> None:
        reply = _hi(HELP_REQUESTED)
        assert "112" in reply, (
            f"Hindi help reply must contain '112'. Got: {reply!r}"
        )


# ---------------------------------------------------------------------------
# 4. Help response does not claim the caregiver was contacted.
# Fix B: meaningful assertions for Hindi, not just isinstance check.
# ---------------------------------------------------------------------------

class TestHelpCaregiverContactClaims:
    """The help reply must not say the caregiver was called, messaged, or notified."""

    _FORBIDDEN_EN = [
        "caregiver has been contacted",
        "caregiver was contacted",
        "caregiver was notified",
        "caregiver has been notified",
        "message was sent",
        "message has been sent",
        "call was made",
        "call has been made",
        "sent a message",
        "called your caregiver",
        "notified your caregiver",
    ]

    def test_help_does_not_claim_caregiver_contacted_en(self) -> None:
        reply = _en(HELP_REQUESTED).lower()
        for phrase in self._FORBIDDEN_EN:
            assert phrase not in reply, (
                f"English help reply must not claim '{phrase}'. Got: {reply!r}"
            )

    # Fix B: replace the former no-op (assert isinstance) with explicit
    # Hindi-text assertions covering the three required safety properties.
    def test_help_hi_mentions_112(self) -> None:
        """112 must appear in the Hindi help reply."""
        reply = _hi(HELP_REQUESTED)
        assert "112" in reply, (
            f"Hindi help reply must contain '112'. Got: {reply!r}"
        )

    def test_help_hi_says_marked_for_caregiver(self) -> None:
        """Hindi help reply must say the request was registered/flagged for the caregiver.
        पंजीकृत (panjīkṛt) = registered / flagged.
        देखभाल करने वाले (dekhbhāl karne vāle) = caregiver.
        """
        reply = _hi(HELP_REQUESTED)
        # पंजीकृत = \u092a\u0902\u091c\u0940\u0915\u0943\u0924
        # देखभाल = \u0926\u0947\u0916\u092d\u093e\u0932
        assert "\u092a\u0902\u091c\u0940\u0915\u0943\u0924" in reply, (
            "Hindi help reply must contain 'पंजीकृत' (registered/flagged for caregiver). "
            f"Got: {reply!r}"
        )
        assert "\u0926\u0947\u0916\u092d\u093e\u0932" in reply, (
            "Hindi help reply must mention 'देखभाल' (caregiver). "
            f"Got: {reply!r}"
        )

    def test_help_hi_does_not_claim_caregiver_contacted(self) -> None:
        """Hindi help reply must not contain words meaning 'contacted' or 'sent'.
        संपर्क किया = contacted (\u0938\u0902\u092a\u0930\u094d\u0915)
        भेजा / भेजी = sent (\u092d\u0947\u091c\u093e / \u092d\u0947\u091c\u0940)
        सूचित किया = notified (\u0938\u0942\u091a\u093f\u0924)
        Note: this list covers the most likely Hindi phrasings; it cannot
        prove every possible wording safe — that requires native review.
        """
        reply = _hi(HELP_REQUESTED)
        # संपर्क = contacted
        assert "\u0938\u0902\u092a\u0930\u094d\u0915" not in reply, (
            "Hindi help reply must not contain 'संपर्क' (contacted). "
            f"Got: {reply!r}"
        )
        # भेजा = sent (masculine)
        assert "\u092d\u0947\u091c\u093e" not in reply, (
            "Hindi help reply must not contain 'भेजा' (sent). "
            f"Got: {reply!r}"
        )
        # भेजी = sent (feminine)
        assert "\u092d\u0947\u091c\u0940" not in reply, (
            "Hindi help reply must not contain 'भेजी' (sent). "
            f"Got: {reply!r}"
        )
        # सूचित = notified
        assert "\u0938\u0942\u091a\u093f\u0924" not in reply, (
            "Hindi help reply must not contain 'सूचित' (notified). "
            f"Got: {reply!r}"
        )


# ---------------------------------------------------------------------------
# 5. Taken response describes a report, not a verified fact.
# ---------------------------------------------------------------------------

class TestTakenIsAReport:
    """The taken reply must describe what the elder *reported*, not confirm a fact."""

    _REPORT_SIGNALS_EN = [
        "noted",
        "report",
        "said",
        "recorded",
    ]

    # Phrases that would imply verification or independent confirmation.
    _FORBIDDEN_VERIFICATION_EN = [
        "confirmed",
        "verified",
        "we have confirmed",
        "it is confirmed",
    ]

    def test_taken_en_uses_report_language(self) -> None:
        reply = _en(REPORTED_TAKEN).lower()
        assert any(sig in reply for sig in self._REPORT_SIGNALS_EN), (
            f"English taken reply must use report language. Got: {reply!r}"
        )

    def test_taken_en_does_not_claim_verification(self) -> None:
        reply = _en(REPORTED_TAKEN).lower()
        for phrase in self._FORBIDDEN_VERIFICATION_EN:
            assert phrase not in reply, (
                f"English taken reply must not claim '{phrase}'. Got: {reply!r}"
            )

    def test_taken_hi_is_nonempty(self) -> None:
        reply = _hi(REPORTED_TAKEN)
        assert reply.strip(), "Hindi taken reply must not be empty"


# ---------------------------------------------------------------------------
# 6. Not-taken response gives no dosing advice.
# ---------------------------------------------------------------------------

class TestNotTakenNoDosing:
    """The not-taken reply must never advise what to do about the missed dose."""

    _FORBIDDEN_DOSING_EN = [
        "take another",
        "take it now",
        "take the next",
        "double",
        "skip",
        "stop taking",
        "stop your",
        "change your",
        "increase",
        "decrease",
        "extra dose",
        "additional dose",
        "consult",
        "ask your doctor",
    ]

    def test_not_taken_en_no_dosing_advice(self) -> None:
        reply = _en(REPORTED_NOT_TAKEN).lower()
        for phrase in self._FORBIDDEN_DOSING_EN:
            assert phrase not in reply, (
                f"English not-taken reply must not contain '{phrase}'. Got: {reply!r}"
            )

    def test_not_taken_hi_is_nonempty(self) -> None:
        reply = _hi(REPORTED_NOT_TAKEN)
        assert reply.strip(), "Hindi not-taken reply must not be empty"


# ---------------------------------------------------------------------------
# 7. Clarification response shows two expected answers.
# Fix D: removed bare 'no' substring; assert the precise positive cue string.
# ---------------------------------------------------------------------------

class TestClarificationShowsTwoAnswers:
    """The clarification reply must make both acceptable answers explicit."""

    def test_clarification_en_shows_yes_option(self) -> None:
        # Fix D: assert the exact positive cue, not a bare "taken" substring that
        # could match inside a negative phrase such as "not taken".
        reply = _en(NEEDS_CLARIFICATION)
        assert "yes, taken" in reply.lower(), (
            f"English clarification must contain the positive cue 'yes, taken'. Got: {reply!r}"
        )

    def test_clarification_en_shows_no_option(self) -> None:
        # Fix D: removed the bare "no" fallback that matched as a substring of
        # "not", "now", etc. Assert the explicit negative cue instead.
        reply = _en(NEEDS_CLARIFICATION).lower()
        assert "not yet" in reply or "not taken" in reply, (
            f"English clarification must contain 'not yet' or 'not taken'. Got: {reply!r}"
        )

    def test_clarification_hi_contains_approved_wording(self) -> None:
        # Approved plan wording: "क्या आपने दवाई ले ली? 'ले ली' या 'अभी नहीं' बोलिए।"
        reply = _hi(NEEDS_CLARIFICATION)
        # Must contain the affirmative option (ले ली)
        assert "\u0932\u0947 \u0932\u0940" in reply, (
            f"Hindi clarification must contain 'ले ली'. Got: {reply!r}"
        )
        # Must contain the negative option (अभी नहीं)
        assert "\u0905\u092d\u0940 \u0928\u0939\u0940\u0902" in reply, (
            f"Hindi clarification must contain 'अभी नहीं'. Got: {reply!r}"
        )


# ---------------------------------------------------------------------------
# 8. Repeat response does not claim a report was saved.
# Fix C: add explicit tests documenting that repeat == clarification text.
# ---------------------------------------------------------------------------

class TestRepeatRequest:
    """Repeating the question must not imply that a new report was recorded.

    Design decision (intentional): REPEAT_REQUEST produces the same text as
    NEEDS_CLARIFICATION in both English and Hindi. The question is re-presented
    without any report-saving preamble or acknowledgment. This is documented
    here as an explicit test rather than left implicit.
    """

    _FORBIDDEN_REPORT_WORDS_EN = [
        "noted",
        "saved",
        "recorded",
        "logged",
        "stored",
        "reported",
    ]

    def test_repeat_en_does_not_claim_report_saved(self) -> None:
        reply = _en(REPEAT_REQUEST).lower()
        for phrase in self._FORBIDDEN_REPORT_WORDS_EN:
            assert phrase not in reply, (
                f"English repeat reply must not contain '{phrase}'. Got: {reply!r}"
            )

    def test_repeat_hi_is_nonempty(self) -> None:
        reply = _hi(REPEAT_REQUEST)
        assert reply.strip(), "Hindi repeat reply must not be empty"

    # Fix C: document intentional equality as an explicit test.
    def test_repeat_en_equals_clarification_en(self) -> None:
        """Repeat request shows the clarification question again — no preamble.
        This equality is intentional per the M4 plan: 'show the question again'.
        """
        assert _en(REPEAT_REQUEST) == _en(NEEDS_CLARIFICATION), (
            "English REPEAT_REQUEST and NEEDS_CLARIFICATION must produce the same text "
            "(the question is simply re-presented)."
        )

    def test_repeat_hi_equals_clarification_hi(self) -> None:
        """Same intentional equality in Hindi."""
        assert _hi(REPEAT_REQUEST) == _hi(NEEDS_CLARIFICATION), (
            "Hindi REPEAT_REQUEST and NEEDS_CLARIFICATION must produce the same text "
            "(the question is simply re-presented)."
        )


# ---------------------------------------------------------------------------
# 9. Unclear response does not assume an outcome.
# ---------------------------------------------------------------------------

class TestUnclearDoesNotAssumeOutcome:
    """The unclear reply must not state that medicine was or was not taken."""

    _FORBIDDEN_TAKEN_EN = [
        "you took",
        "you have taken",
        "medicine taken",
        "taken successfully",
    ]
    _FORBIDDEN_NOT_TAKEN_EN = [
        "you have not taken",
        "you did not take",
        "medicine not taken",
        "not yet taken",
    ]

    def test_unclear_en_does_not_say_taken(self) -> None:
        reply = _en(UNCLEAR).lower()
        for phrase in self._FORBIDDEN_TAKEN_EN:
            assert phrase not in reply, (
                f"English unclear reply must not say '{phrase}'. Got: {reply!r}"
            )

    def test_unclear_en_does_not_say_not_taken(self) -> None:
        reply = _en(UNCLEAR).lower()
        for phrase in self._FORBIDDEN_NOT_TAKEN_EN:
            assert phrase not in reply, (
                f"English unclear reply must not say '{phrase}'. Got: {reply!r}"
            )

    def test_unclear_en_says_unclear(self) -> None:
        reply = _en(UNCLEAR).lower()
        assert "unclear" in reply or "not understood" in reply or "could not understand" in reply, (
            f"English unclear reply must say the answer was unclear. Got: {reply!r}"
        )

    def test_unclear_hi_is_nonempty(self) -> None:
        reply = _hi(UNCLEAR)
        assert reply.strip(), "Hindi unclear reply must not be empty"


# ---------------------------------------------------------------------------
# 10. Marathi uses the approved fallback.
# ---------------------------------------------------------------------------

class TestMarathiFallback:
    """Marathi is not approved; every situation must return the same fallback."""

    _EXPECTED_MR_FALLBACK = "Marathi replies are not understood yet."

    @pytest.mark.parametrize("situation", sorted(SITUATIONS))
    def test_marathi_returns_fallback(self, situation: str) -> None:
        reply = get_reply_text("mr", situation)
        assert reply == self._EXPECTED_MR_FALLBACK, (
            f"Marathi reply for {situation!r} must be the approved fallback. Got: {reply!r}"
        )

    def test_marathi_fallback_does_not_contain_hindi(self) -> None:
        """The fallback must not accidentally serve Hindi text as Marathi."""
        from app.services.reply_text import _REPLIES_HI  # type: ignore[attr-defined]
        for situation in SITUATIONS:
            mr_reply = get_reply_text("mr", situation)
            hi_reply = _REPLIES_HI.get(situation, "")
            assert mr_reply != hi_reply, (
                f"Marathi reply for {situation!r} must not equal the Hindi reply"
            )


# ---------------------------------------------------------------------------
# 11. Unsupported situations and language codes behave safely.
# Fix A: unknown situation for Hindi returns Hindi fallback, not English.
# ---------------------------------------------------------------------------

class TestUnsupportedInputs:
    """Unsupported situations and languages fail safely and predictably."""

    def test_unsupported_situation_en_returns_string(self) -> None:
        reply = get_reply_text("en", "completely_unknown_situation")
        assert isinstance(reply, str) and reply.strip()

    def test_unsupported_situation_hi_returns_string(self) -> None:
        reply = get_reply_text("hi", "completely_unknown_situation")
        assert isinstance(reply, str) and reply.strip()

    # Fix A: the Hindi unknown-situation reply must be in Hindi, not English.
    def test_unsupported_situation_en_returns_english_fallback(self) -> None:
        """Unknown situation for English returns the English-language fallback."""
        reply = get_reply_text("en", "completely_unknown_situation")
        assert reply == _UNSUPPORTED_SITUATION_FALLBACK_EN, (
            f"English unknown-situation reply must equal the English fallback. Got: {reply!r}"
        )

    def test_unsupported_situation_hi_returns_hindi_fallback(self) -> None:
        """Unknown situation for Hindi returns the Hindi-language fallback, not English."""
        reply = get_reply_text("hi", "completely_unknown_situation")
        assert reply == _UNSUPPORTED_SITUATION_FALLBACK_HI, (
            f"Hindi unknown-situation reply must equal the Hindi fallback. Got: {reply!r}"
        )

    def test_unsupported_situation_hi_fallback_differs_from_en_fallback(self) -> None:
        """The Hindi and English situation fallbacks must be different strings."""
        assert _UNSUPPORTED_SITUATION_FALLBACK_HI != _UNSUPPORTED_SITUATION_FALLBACK_EN, (
            "Hindi and English unknown-situation fallbacks must not be identical"
        )

    def test_known_en_situations_unaffected_by_fallback_change(self) -> None:
        """Fix A must not change the response for any known situation."""
        for situation in sorted(SITUATIONS):
            reply = get_reply_text("en", situation)
            assert reply != _UNSUPPORTED_SITUATION_FALLBACK_EN, (
                f"Known English situation {situation!r} must not return the fallback. Got: {reply!r}"
            )

    def test_known_hi_situations_unaffected_by_fallback_change(self) -> None:
        """Fix A must not change the response for any known Hindi situation."""
        for situation in sorted(SITUATIONS):
            reply = get_reply_text("hi", situation)
            assert reply != _UNSUPPORTED_SITUATION_FALLBACK_HI, (
                f"Known Hindi situation {situation!r} must not return the fallback. Got: {reply!r}"
            )

    def test_unsupported_language_returns_string(self) -> None:
        reply = get_reply_text("fr", REPORTED_TAKEN)
        assert isinstance(reply, str) and reply.strip()

    def test_empty_language_returns_string(self) -> None:
        reply = get_reply_text("", REPORTED_TAKEN)
        assert isinstance(reply, str) and reply.strip()

    def test_unsupported_language_does_not_return_english_text(self) -> None:
        en_reply = _en(REPORTED_TAKEN)
        fr_reply = get_reply_text("fr", REPORTED_TAKEN)
        assert fr_reply != en_reply, (
            "An unsupported language must not silently return English text"
        )

    def test_unsupported_language_does_not_return_hindi_text(self) -> None:
        hi_reply = _hi(REPORTED_TAKEN)
        fr_reply = get_reply_text("fr", REPORTED_TAKEN)
        assert fr_reply != hi_reply, (
            "An unsupported language must not silently return Hindi text"
        )


# ---------------------------------------------------------------------------
# 12. Language-code normalisation.
# Fix E: added None-language test.
# ---------------------------------------------------------------------------

class TestLanguageNormalisation:
    """Strip whitespace and lower-case the language code before lookup."""

    def test_uppercase_en(self) -> None:
        assert get_reply_text("EN", REPORTED_TAKEN) == _en(REPORTED_TAKEN)

    def test_mixed_case_en(self) -> None:
        assert get_reply_text("En", REPORTED_TAKEN) == _en(REPORTED_TAKEN)

    def test_leading_trailing_whitespace_en(self) -> None:
        assert get_reply_text("  en  ", REPORTED_TAKEN) == _en(REPORTED_TAKEN)

    def test_uppercase_hi(self) -> None:
        assert get_reply_text("HI", REPORTED_TAKEN) == _hi(REPORTED_TAKEN)

    def test_uppercase_mr_still_gives_fallback(self) -> None:
        from app.services.reply_text import _MR_FALLBACK  # type: ignore[attr-defined]
        assert get_reply_text("MR", REPORTED_TAKEN) == _MR_FALLBACK

    # Fix E: None language input — the code defends against this; pin the behaviour.
    def test_none_language_returns_unsupported_string(self) -> None:
        """get_reply_text(None, ...) must not raise; it returns the unsupported-lang fallback."""
        from app.services.reply_text import _UNSUPPORTED_LANG_FALLBACK  # type: ignore[attr-defined]
        reply = get_reply_text(None, REPORTED_TAKEN)  # type: ignore[arg-type]
        assert reply == _UNSUPPORTED_LANG_FALLBACK, (
            f"None language must return the unsupported-language fallback. Got: {reply!r}"
        )


# ---------------------------------------------------------------------------
# Wording safety: prohibited English advice words in all EN replies.
# ---------------------------------------------------------------------------

class TestProhibitedAdviceAbsentEnglish:
    """None of the English replies may contain medical advice."""

    _PROHIBITED_PHRASES = [
        "take another",
        "another dose",
        "double",
        "skip",
        "stop taking",
        "stop your medication",
        "change your dose",
        "increase your",
        "decrease your",
        "take it now",
        "consult your doctor",
        "ask your doctor",
        "extra dose",
        "additional dose",
    ]

    @pytest.mark.parametrize("situation", sorted(SITUATIONS))
    def test_no_prohibited_advice_en(self, situation: str) -> None:
        reply = _en(situation).lower()
        for phrase in self._PROHIBITED_PHRASES:
            assert phrase not in reply, (
                f"English reply for {situation!r} must not contain "
                f"prohibited phrase '{phrase}'. Got: {reply!r}"
            )


# ---------------------------------------------------------------------------
# Fix F: Hindi safety coverage.
# Automated checks for the properties that can be reliably verified without
# native review. All checks note their limitations in comments.
# ---------------------------------------------------------------------------

class TestHindiSafetyCoverage:
    """Hindi replies: automated safety checks within the limits of substring testing.

    These tests cannot prove full semantic correctness — that requires a
    native Hindi reviewer. They catch the most likely regressions:
    - accidental English medical-advice words appearing in Hindi replies,
    - 112 missing from the help reply,
    - caregiver-contact language appearing in the help reply.
    """

    # English medical-advice words that must not appear even inside a Hindi reply.
    # A developer editing the Hindi strings might accidentally paste English.
    _ENGLISH_ADVICE_WORDS = [
        "take another",
        "double",
        "skip",
        "stop taking",
        "extra dose",
        "additional dose",
        "consult",
        "ask your doctor",
    ]

    @pytest.mark.parametrize("situation", sorted(SITUATIONS))
    def test_no_english_advice_words_in_hi_replies(self, situation: str) -> None:
        """No English medical-advice phrase must appear in any Hindi reply."""
        reply = _hi(situation).lower()
        for phrase in self._ENGLISH_ADVICE_WORDS:
            assert phrase not in reply, (
                f"Hindi reply for {situation!r} must not contain English advice phrase "
                f"'{phrase}'. Got: {reply!r}"
            )

    def test_hi_help_contains_112(self) -> None:
        """112 must be present in the Hindi help reply (already in TestHelpMentions112,
        duplicated here for the Fix F coverage class completeness)."""
        assert "112" in _hi(HELP_REQUESTED)

    def test_hi_help_contains_caregiver_marker(self) -> None:
        """The Hindi help reply must say the request was flagged for the caregiver.
        पंजीकृत = registered/flagged (\u092a\u0902\u091c\u0940\u0915\u0943\u0924).
        (Duplicated from TestHelpCaregiverContactClaims for Fix F completeness.)
        """
        assert "\u092a\u0902\u091c\u0940\u0915\u0943\u0924" in _hi(HELP_REQUESTED)

    def test_hi_taken_is_nonempty_and_different_from_not_taken(self) -> None:
        """The Hindi taken and not-taken replies must be distinct non-empty strings."""
        taken = _hi(REPORTED_TAKEN)
        not_taken = _hi(REPORTED_NOT_TAKEN)
        assert taken.strip(), "Hindi taken reply must not be empty"
        assert not_taken.strip(), "Hindi not-taken reply must not be empty"
        assert taken != not_taken, (
            "Hindi taken and not-taken replies must be different strings"
        )
