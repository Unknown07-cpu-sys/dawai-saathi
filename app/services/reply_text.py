"""Fixed response text for the M4 Stage 4 reply module.

This module maps (language_code, situation) pairs to short, plain-language
reply strings that can be spoken or displayed to an elder.

DESIGN PRINCIPLES
-----------------
*  Pure Python: no database, no network, no FastAPI, no LLM.
*  Deterministic: the same inputs always produce the same output.
*  Safe: responses describe what the system *recorded*, never what
   it *verified*. No medical advice, no dosing instructions.
*  Accessible: short sentences, respectful register, legible to an
   older person.

SUPPORTED SITUATIONS
--------------------
reported_taken      Elder said they took the medicine.
reported_not_taken  Elder said they have not taken it yet.
needs_clarification The reply was ambiguous; ask again with cues.
unclear             The reply was not understood or was marked unclear.
repeat_request      Elder asked the question to be repeated.
help_requested      Elder asked for help or signalled distress.

LANGUAGE CODES
--------------
en    English
hi    Hindi (Devanagari and transliteration mixed, plain-text safe)
mr    Marathi — NOT AVAILABLE. No native Marathi review has been
      completed or approved (M4_PHRASE_REVIEW.md, approved decision 1).
      Returns the approved fallback: "Marathi replies are not understood yet."

Any other language code is treated as unsupported and returns the
unsupported-language fallback sentence.

MARATHI NOTE
------------
Marathi will only be added after a Marathi-speaking reviewer has checked
every phrase and every fixed spoken response (M4_PHRASE_REVIEW.md, final
section). Do not add Marathi text here without that review.

NATIVE-REVIEW FLAGS (pending Hindi reviewer sign-off)
------------------------------------------------------
*  hi / reported_taken  — "सूचना" (sūchanā) means "information/notice";
   a reviewer should confirm it conveys self-report rather than a system
   notification, or suggest a clearer word.
*  hi / unclear         — "पाया" is masculine past tense; a reviewer
   should confirm whether a gender-neutral or feminine form is preferred
   for a system speaking about itself.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Situation constants — use these instead of bare strings where possible.
# ---------------------------------------------------------------------------
REPORTED_TAKEN = "reported_taken"
REPORTED_NOT_TAKEN = "reported_not_taken"
NEEDS_CLARIFICATION = "needs_clarification"
UNCLEAR = "unclear"
REPEAT_REQUEST = "repeat_request"
HELP_REQUESTED = "help_requested"

#: All situations this module handles.
SITUATIONS = frozenset(
    {
        REPORTED_TAKEN,
        REPORTED_NOT_TAKEN,
        NEEDS_CLARIFICATION,
        UNCLEAR,
        REPEAT_REQUEST,
        HELP_REQUESTED,
    }
)

# ---------------------------------------------------------------------------
# Language codes recognised by this module.
# ---------------------------------------------------------------------------
_LANG_EN = "en"
_LANG_HI = "hi"
_LANG_MR = "mr"

# ---------------------------------------------------------------------------
# Reply text tables.
#
# Wording rules (checked by tests):
#   - reported_taken / reported_not_taken: describe a *report*, not a fact.
#     Use "I have noted your report that …" or "I have noted that you said …".
#   - help_requested: mention 112, say the request was flagged for the
#     caregiver. Never claim the caregiver was contacted or a message sent.
#   - needs_clarification: show both expected answers explicitly.
#   - repeat_request: show the question again; do NOT imply a new report.
#     Intentionally identical to needs_clarification text: the question is
#     simply repeated without any report-saving preamble.
#   - unclear: say the answer was unclear; do NOT imply taken or not-taken.
#   - Prohibited in any situation: take another dose, double the dose, skip
#     a dose, stop taking, or any other dosing instruction.
# ---------------------------------------------------------------------------

_REPLIES_EN: dict[str, str] = {
    REPORTED_TAKEN: (
        "I have noted your report that you took your medicine. Thank you."
    ),
    REPORTED_NOT_TAKEN: (
        "I have noted that you said you have not taken it yet."
    ),
    NEEDS_CLARIFICATION: (
        "Did you take your medicine? Please say 'yes, taken' or 'not yet'."
    ),
    UNCLEAR: (
        "I could not understand your answer. It has been marked as unclear."
    ),
    # Intentionally identical to NEEDS_CLARIFICATION: a repeat request
    # simply re-presents the question without any report-saving acknowledgment.
    REPEAT_REQUEST: (
        "Did you take your medicine? Please say 'yes, taken' or 'not yet'."
    ),
    HELP_REQUESTED: (
        "I have noted that you asked for help and marked it for your caregiver. "
        "If this is an emergency, call 112 now."
    ),
}

_REPLIES_HI: dict[str, str] = {
    REPORTED_TAKEN: (
        # "I have noted the information of your medicine-taking. Thank you."
        # NATIVE-REVIEW FLAG: "सूचना" — see module docstring.
        "\u092e\u0948\u0902\u0928\u0947 \u0906\u092a\u0915\u0940 \u0926\u0935\u093e\u0908 \u0932\u0947\u0928\u0947 \u0915\u0940 \u0938\u0942\u091a\u0928\u093e \u0928\u094b\u091f \u0915\u0930 \u0932\u0940 \u0939\u0948\u0964 \u0927\u0928\u094d\u092f\u0935\u093e\u0926\u0964"
    ),
    REPORTED_NOT_TAKEN: (
        # "I have noted that you said you have not taken medicine yet."
        "\u092e\u0948\u0902\u0928\u0947 \u0928\u094b\u091f \u0915\u0930 \u0932\u093f\u092f\u093e \u0939\u0948 \u0915\u093f \u0906\u092a\u0928\u0947 \u0915\u0939\u093e \u0915\u093f \u0906\u092a\u0928\u0947 \u0905\u092d\u0940 \u0926\u0935\u093e\u0908 \u0928\u0939\u0940\u0902 \u0932\u0940\u0964"
    ),
    NEEDS_CLARIFICATION: (
        # Approved plan wording: "क्या आपने दवाई ले ली? 'ले ली' या 'अभी नहीं' बोलिए।"
        "\u0915\u094d\u092f\u093e \u0906\u092a\u0928\u0947 \u0926\u0935\u093e\u0908 \u0932\u0947 \u0932\u0940? "
        "'\u0932\u0947 \u0932\u0940' \u092f\u093e '\u0905\u092d\u0940 \u0928\u0939\u0940\u0902' \u092c\u094b\u0932\u093f\u090f\u0964"
    ),
    UNCLEAR: (
        # "I could not understand your answer. It has been marked as unclear."
        # NATIVE-REVIEW FLAG: "पाया" is masculine — see module docstring.
        "\u092e\u0948\u0902 \u0906\u092a\u0915\u093e \u091c\u0935\u093e\u092c \u0938\u092e\u091d \u0928\u0939\u0940\u0902 \u092a\u093e\u092f\u093e\u0964 "
        "\u0907\u0938\u0947 \u0905\u0938\u094d\u092a\u0937\u094d\u091f \u0926\u0930\u094d\u091c \u0915\u093f\u092f\u093e \u0917\u092f\u093e \u0939\u0948\u0964"
    ),
    # Intentionally identical to NEEDS_CLARIFICATION: a repeat request
    # simply re-presents the question without any report-saving acknowledgment.
    REPEAT_REQUEST: (
        "\u0915\u094d\u092f\u093e \u0906\u092a\u0928\u0947 \u0926\u0935\u093e\u0908 \u0932\u0947 \u0932\u0940? "
        "'\u0932\u0947 \u0932\u0940' \u092f\u093e '\u0905\u092d\u0940 \u0928\u0939\u0940\u0902' \u092c\u094b\u0932\u093f\u090f\u0964"
    ),
    HELP_REQUESTED: (
        # "I have noted that you asked for help and marked it for your caregiver.
        #  If this is an emergency, call 112 now."
        "\u092e\u0948\u0902\u0928\u0947 \u0928\u094b\u091f \u0915\u0930 \u0932\u093f\u092f\u093e \u0939\u0948 \u0915\u093f "
        "\u0906\u092a\u0928\u0947 \u092e\u0926\u0926 \u092e\u093e\u0902\u0917\u0940 \u0939\u0948, "
        "\u0914\u0930 \u0907\u0938\u0947 \u0906\u092a\u0915\u0947 \u0926\u0947\u0916\u092d\u093e\u0932 \u0915\u0930\u0928\u0947 \u0935\u093e\u0932\u0947 \u0915\u0947 \u0932\u093f\u090f "
        "\u092a\u0902\u091c\u0940\u0915\u0943\u0924 \u0915\u093f\u092f\u093e \u0917\u092f\u093e \u0939\u0948\u0964 "
        "\u0905\u0917\u0930 \u092f\u0939 \u0906\u092a\u093e\u0924\u0915\u093e\u0932\u0940\u0928 \u0938\u094d\u0925\u093f\u0924\u093f \u0939\u0948, "
        "\u0924\u094b \u0905\u092d\u0940 112 \u092a\u0930 \u092b\u093c\u094b\u0928 \u0915\u0930\u0947\u0902\u0964"
    ),
}

# Marathi fallback — approved plan wording.
_MR_FALLBACK = "Marathi replies are not understood yet."

# Fallback for any other unsupported language.
_UNSUPPORTED_LANG_FALLBACK = "This language is not supported yet."

# Per-language fallbacks for an unrecognised situation.
# Using separate strings per language ensures a Hindi speaker never receives
# an English error message when an unknown situation key is passed.
_UNSUPPORTED_SITUATION_FALLBACK_EN = (
    "I am sorry, something went wrong. Please try again."
)
_UNSUPPORTED_SITUATION_FALLBACK_HI = (
    # "I am sorry, something went wrong. Please try again."
    "\u092e\u0941\u091d\u0947 \u0916\u0947\u0926 \u0939\u0948, \u0915\u0941\u091b \u0917\u0932\u0924 \u0939\u094b \u0917\u092f\u093e\u0964 "
    "\u0915\u0943\u092a\u092f\u093e \u092b\u093f\u0930 \u0938\u0947 \u0915\u094b\u0936\u093f\u0936 \u0915\u0930\u0947\u0902\u0964"
)

# Map from language code to its per-language situation fallback.
_SITUATION_FALLBACKS: dict[str, str] = {
    _LANG_EN: _UNSUPPORTED_SITUATION_FALLBACK_EN,
    _LANG_HI: _UNSUPPORTED_SITUATION_FALLBACK_HI,
}


def get_reply_text(language: str, situation: str) -> str:
    """Return the fixed reply string for the given language and situation.

    Parameters
    ----------
    language:
        A BCP-47-style language code. Currently supported: ``"en"`` (English),
        ``"hi"`` (Hindi). ``"mr"`` returns the Marathi fallback message because
        no native Marathi review has been completed. Any other code also returns
        the unsupported-language fallback.

        Language codes are normalised before lookup: leading/trailing whitespace
        is stripped and the code is lower-cased, so ``"EN"``, ``"Hi "``, and
        ``"en"`` all resolve to English. Non-string values (e.g. ``None``) are
        treated as an unsupported language.

    situation:
        One of the recognised situation strings. Use the module-level constants
        (``REPORTED_TAKEN``, ``HELP_REQUESTED``, etc.) to avoid typos.
        An unrecognised situation returns a language-appropriate fallback; a
        Hindi speaker will never receive an English error message.

    Returns
    -------
    str
        A short, respectful, plain-text reply in the requested language.
        Never empty.

    Examples
    --------
    >>> get_reply_text("en", "reported_taken")
    'I have noted your report that you took your medicine. Thank you.'

    >>> get_reply_text("hi", "needs_clarification")
    "क्या आपने दवाई ले ली? 'ले ली' या 'अभी नहीं' बोलिए।"

    >>> get_reply_text("mr", "reported_taken")
    'Marathi replies are not understood yet.'

    >>> get_reply_text("hi", "unknown_situation")
    'मुझे खेद है, कुछ गलत हो गया। कृपया फिर से कोशिश करें।'
    """
    # Normalise: strip whitespace and lower-case the language code so that
    # "EN", "Hi ", etc. are accepted alongside the canonical forms.
    # Non-string values map to "" which falls through to the unsupported path.
    lang = language.strip().lower() if isinstance(language, str) else ""

    if lang == _LANG_EN:
        table = _REPLIES_EN
    elif lang == _LANG_HI:
        table = _REPLIES_HI
    elif lang == _LANG_MR:
        return _MR_FALLBACK
    else:
        return _UNSUPPORTED_LANG_FALLBACK

    # Use the language-specific fallback so a Hindi speaker never sees English.
    return table.get(situation, _SITUATION_FALLBACKS[lang])
