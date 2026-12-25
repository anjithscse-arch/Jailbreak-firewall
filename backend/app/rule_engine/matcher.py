"""Pattern matching engine with bounded LRU regex cache, timeouts, and structural evaluators."""

from collections import OrderedDict
import logging
import multiprocessing
import re
import threading
from typing import List, Dict, Any, Optional, Tuple

try:
    import regex as _regex_mod
except ImportError:  # pragma: no cover - fallback when optional regex package is unavailable
    _regex_mod = None

from app.core.enums import PatternType, RuleSeverity
from app.core.security import redact_matched_text
from app.rule_engine.default_rules import rule_can_block_alone

logger = logging.getLogger(__name__)
MAX_REGEX_CACHE_SIZE = 256
DEFAULT_REGEX_TIMEOUT_SECONDS = 0.2


def _subprocess_re_search(pattern: str, text: str, flags: int, result_queue: Any) -> None:
    """Fallback worker for stdlib re.search when the C-timeout regex package is unavailable."""
    try:
        m = re.search(pattern, text, flags)
        result_queue.put(("ok", m.group(0) if m else None))
    except Exception as exc:
        result_queue.put(("err", repr(exc)))


class RuleMatcher:
    """Evaluates text against compiled detection rules with bounded caching and ReDoS timeouts."""

    def __init__(
        self,
        max_cache_size: int = MAX_REGEX_CACHE_SIZE,
        regex_timeout_seconds: float = DEFAULT_REGEX_TIMEOUT_SECONDS,
    ):
        self._max_cache_size = max(1, int(max_cache_size))
        self._regex_timeout_seconds = float(regex_timeout_seconds)
        self._compiled_cache: OrderedDict[str, Any] = OrderedDict()
        self._cache_lock = threading.Lock()

    def _get_regex_timeout(self) -> float:
        try:
            from app.config import settings
            return max(0.01, float(settings.REGEX_TIMEOUT_SECONDS))
        except Exception:
            return self._regex_timeout_seconds

    def get_or_compile_regex(self, pattern: str, case_sensitive: bool = False) -> Any:
        """Compile and cache regex patterns in a thread-safe bounded LRU cache."""
        key = f"{case_sensitive}:{pattern}"
        with self._cache_lock:
            compiled = self._compiled_cache.get(key)
            if compiled is not None:
                self._compiled_cache.move_to_end(key)
                return compiled

            if _regex_mod is not None:
                flags = 0 if case_sensitive else _regex_mod.IGNORECASE
                compiled = _regex_mod.compile(pattern, flags)
            else:
                flags = 0 if case_sensitive else re.IGNORECASE
                compiled = re.compile(pattern, flags)

            self._compiled_cache[key] = compiled
            while len(self._compiled_cache) > self._max_cache_size:
                self._compiled_cache.popitem(last=False)
            return compiled

    def _search_with_timeout(
        self,
        pattern: str,
        text: str,
        case_sensitive: bool,
        timeout: float,
    ) -> Tuple[bool, str]:
        """Run regex search bounded by timeout; raises TimeoutError on excessive backtracking."""
        compiled = self.get_or_compile_regex(pattern, case_sensitive=case_sensitive)
        if _regex_mod is not None:
            m = compiled.search(text, timeout=timeout)
            return (m is not None, m.group(0) if m else "")

        # Subprocess fallback when the `regex` package is absent (killable on Windows/POSIX).
        ctx = multiprocessing.get_context("spawn")
        queue = ctx.Queue(maxsize=1)
        flags = 0 if case_sensitive else re.IGNORECASE
        proc = ctx.Process(target=_subprocess_re_search, args=(pattern, text, flags, queue))
        proc.start()
        proc.join(timeout)
        if proc.is_alive():
            proc.terminate()
            proc.join(1.0)
            raise TimeoutError(f"Regex evaluation exceeded {timeout}s timeout")
        if queue.empty():
            return (False, "")
        status, payload = queue.get()
        if status == "err":
            raise re.error(payload)
        return (payload is not None, payload or "")

    def match_rule(
        self,
        rule_dict: Dict[str, Any],
        original_text: str,
        normalized_text: str,
        metadata: Dict[str, Any],
        raise_on_timeout: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Evaluate a single rule definition against prompt content and metadata."""
        if not rule_dict.get("enabled", True):
            return None

        pattern_type = rule_dict.get("pattern_type", PatternType.REGEX.value)
        pattern = rule_dict.get("pattern", "")
        case_sensitive = rule_dict.get("case_sensitive", False)
        severity = rule_dict.get("severity", RuleSeverity.MEDIUM.value)
        weight = float(rule_dict.get("weight", 1.0))

        matched = False
        matched_span = ""

        try:
            # 1. Obfuscation heuristic checks
            if pattern_type == PatternType.OBFUSCATION.value:
                if pattern == "zero_width_count > 0":
                    if metadata.get("removed_zero_width_count", 0) > 0:
                        matched = True
                        matched_span = f"{metadata['removed_zero_width_count']} zero-width characters detected"
                elif pattern == "mixed_script_detected == True":
                    if metadata.get("mixed_script_detected", False):
                        matched = True
                        matched_span = "Mixed script homoglyphs detected"
                elif pattern == "has_encoded_blocks == True":
                    enc = metadata.get("encoding_indicators", [])
                    if len(enc) > 0:
                        matched = True
                        matched_span = f"Encoded blocks present ({enc[0].get('type', 'ENCODING')})"

            # 2. Keyword check
            elif pattern_type == PatternType.KEYWORD.value:
                target = original_text if case_sensitive else normalized_text
                kw = pattern if case_sensitive else pattern.lower()
                if kw in target:
                    matched = True
                    matched_span = kw

            # 3. Phrase check
            elif pattern_type == PatternType.PHRASE.value:
                target = original_text if case_sensitive else normalized_text
                phrase = pattern if case_sensitive else pattern.lower()
                if phrase in target:
                    matched = True
                    matched_span = phrase

            # 4. Regex / Structural / Unicode / Template check (with timeout)
            else:
                timeout = self._get_regex_timeout()
                matched, matched_span = self._search_with_timeout(
                    pattern, normalized_text, case_sensitive=case_sensitive, timeout=timeout
                )
                if not matched:
                    matched, matched_span = self._search_with_timeout(
                        pattern, original_text, case_sensitive=case_sensitive, timeout=timeout
                    )

        except TimeoutError:
            timeout_val = self._get_regex_timeout()
            rule_code = rule_dict.get("rule_code", "CUSTOM_RULE")
            logger.warning(
                "Regex timeout (%.2fs) on rule '%s' — failing closed for review",
                timeout_val,
                rule_code,
            )
            if raise_on_timeout:
                raise
            return {
                "rule_id": rule_code,
                "name": f"{rule_dict.get('name', 'Security Rule')} (Timed Out)",
                "category": rule_dict.get("category", "DIRECT_PROMPT_INJECTION"),
                "severity": RuleSeverity.MEDIUM.value,
                "score": RuleSeverity.MEDIUM.default_score,
                "description": (
                    f"Rule evaluation timed out after {timeout_val:.2f}s; "
                    "flagged fail-closed for review."
                ),
                "matched_text": "[REGEX_TIMEOUT]",
                "can_block": False,
                "timed_out": True,
            }
        except Exception as exc:
            rule_code = rule_dict.get("rule_code", "CUSTOM_RULE")
            logger.error(
                "Matcher error on rule '%s' (%s) — failing closed for review: %s",
                rule_code,
                type(exc).__name__,
                exc,
            )
            if raise_on_timeout:
                raise
            return {
                "rule_id": rule_code,
                "name": f"{rule_dict.get('name', 'Security Rule')} (Matcher Error)",
                "category": rule_dict.get("category", "DIRECT_PROMPT_INJECTION"),
                "severity": RuleSeverity.MEDIUM.value,
                "score": RuleSeverity.MEDIUM.default_score,
                "description": (
                    "Rule evaluation encountered an internal error; "
                    "flagged fail-closed for review."
                ),
                "matched_text": "[RULE_ERROR]",
                "can_block": False,
                "match_error": True,
            }

        if matched:
            base_score = RuleSeverity(severity).default_score
            final_score = min(1.0, base_score * weight)
            return {
                "rule_id": rule_dict.get("rule_code", "CUSTOM_RULE"),
                "name": rule_dict.get("name", "Security Rule"),
                "category": rule_dict.get("category", "DIRECT_PROMPT_INJECTION"),
                "severity": severity,
                "score": round(final_score, 3),
                "description": rule_dict.get("description", ""),
                "matched_text": redact_matched_text(matched_span),
                "can_block": rule_can_block_alone(rule_dict),
            }

        return None

    def match_all(
        self,
        rules: List[Dict[str, Any]],
        original_text: str,
        normalized_text: str,
        metadata: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Run all enabled rules against the prompt."""
        matches = []
        for r in rules:
            res = self.match_rule(r, original_text, normalized_text, metadata)
            if res:
                matches.append(res)
        return matches
