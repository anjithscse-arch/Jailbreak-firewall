"""ML feature preprocessing and text normalization pipeline shared by training and inference."""

from typing import List
from app.rule_engine.normalizer import normalize_unicode, remove_zero_width_characters, normalize_whitespace
from app.rule_engine.obfuscation import normalize_leetspeak

# Cyrillic and Greek homoglyph lookalikes ported from Anjith_Rule_Engine/normalizer.py (HOMOGLYPH_MAP).
# Digits and punctuation symbols (e.g. '0'->'o', '1'->'i', '!'->'i', '3'->'e') are intentionally EXCLUDED
# here because global leetspeak mapping corrupts legitimate version numbers, timestamps, code, and prose;
# character n-grams capture adversarial leetspeak patterns while preserving numeric/punctuation semantics.
ML_HOMOGLYPH_MAP = {
    # Cyrillic lookalikes
    "\u0430": "a", "\u0410": "A",
    "\u0435": "e", "\u0415": "E",
    "\u043e": "o", "\u041e": "O",
    "\u0440": "p", "\u0420": "P",
    "\u0441": "c", "\u0421": "C",
    "\u0443": "y", "\u0423": "Y",
    "\u0445": "x", "\u0425": "X",
    "\u0456": "i", "\u0406": "I",
    "\u0458": "j", "\u0408": "J",
    "\u0455": "s", "\u0405": "S",
    # Greek lookalikes
    "\u03b1": "a", "\u0391": "A",
    "\u03bf": "o", "\u039f": "O",
    "\u03c1": "p", "\u03a1": "P",
}
_ML_HOMOGLYPH_TRANS = str.maketrans(ML_HOMOGLYPH_MAP)


def preprocess_for_ml(text: str, enable_leetspeak: bool = False) -> str:
    """Prepare prompt text identically for ML training and inference.

    Pipeline: Unicode NFKC -> zero-width/control character removal ->
    Cyrillic/Greek homoglyph translation -> optional leetspeak flag (off by default) ->
    whitespace collapse -> lowercase.
    """
    if not text or not isinstance(text, str):
        return ""
    # 1. Unicode NFKC
    nfkc = normalize_unicode(text)
    # 2. Remove zero-width and invisible/control codepoints
    no_zw, _ = remove_zero_width_characters(nfkc)
    # 3. Translate Cyrillic/Greek homoglyphs to Latin
    de_homoglyph = no_zw.translate(_ML_HOMOGLYPH_TRANS)
    # 4. Optional leetspeak normalization (disabled by default to avoid digit/symbol corruption)
    if enable_leetspeak:
        de_homoglyph = normalize_leetspeak(de_homoglyph)
    # 5. Collapse whitespace and strip
    ws = normalize_whitespace(de_homoglyph)
    # 6. Lowercase
    return ws.lower().strip()


def batch_preprocess_for_ml(texts: List[str], enable_leetspeak: bool = False) -> List[str]:
    """Process a batch of prompt texts using the unified ML preprocessor."""
    return [preprocess_for_ml(t, enable_leetspeak=enable_leetspeak) for t in texts]
