"""Rule management schemas."""

import re
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator

try:
    import regex as _regex_mod
except ImportError:  # pragma: no cover
    _regex_mod = None

from app.core.enums import AttackCategory, PatternType, RuleSeverity

_VALID_CATEGORIES = {c.value for c in AttackCategory}
_VALID_PATTERN_TYPES = {p.value for p in PatternType}
_VALID_SEVERITIES = {s.value for s in RuleSeverity}
_NON_REGEX_TYPES = {
    PatternType.KEYWORD.value,
    PatternType.PHRASE.value,
    PatternType.OBFUSCATION.value,
}


def validate_rule_regex(pattern: str, pattern_type: str, case_sensitive: bool = False) -> None:
    """Validate that regex-evaluated rule patterns compile cleanly."""
    if pattern_type in _NON_REGEX_TYPES:
        return
    try:
        if _regex_mod is not None:
            flags = 0 if case_sensitive else _regex_mod.IGNORECASE
            _regex_mod.compile(pattern, flags)
        else:
            flags = 0 if case_sensitive else re.IGNORECASE
            re.compile(pattern, flags)
    except Exception as exc:
        raise ValueError(f"Invalid regex pattern: {exc}") from exc


class RuleCreateRequest(BaseModel):
    rule_code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=3, max_length=128)
    description: str = Field(..., min_length=5, max_length=2000)
    category: str = Field(...)
    pattern_type: str = Field(..., description="keyword, phrase, regex, structural, obfuscation, template, encoded, unicode")
    pattern: str = Field(..., min_length=1, max_length=1000)
    severity: str = Field(..., description="LOW, MEDIUM, HIGH, CRITICAL")
    weight: float = Field(1.0, ge=0.1, le=5.0)
    calibrated_precision: Optional[float] = Field(None, ge=0.0, le=1.0)
    train_attack_hits: int = Field(0, ge=0)
    train_benign_hits: int = Field(0, ge=0)
    enabled: bool = True
    case_sensitive: bool = False

    @field_validator("category")
    @classmethod
    def _check_category(cls, v: str) -> str:
        val = v.upper()
        if val not in _VALID_CATEGORIES:
            raise ValueError(f"Invalid category '{v}'.")
        return val

    @field_validator("pattern_type")
    @classmethod
    def _check_pattern_type(cls, v: str) -> str:
        val = v.lower()
        if val not in _VALID_PATTERN_TYPES:
            raise ValueError(f"Invalid pattern_type '{v}'.")
        return val

    @field_validator("severity")
    @classmethod
    def _check_severity(cls, v: str) -> str:
        val = v.upper()
        if val not in _VALID_SEVERITIES:
            raise ValueError(f"Invalid severity '{v}'.")
        return val

    @model_validator(mode="after")
    def _check_regex(self):
        validate_rule_regex(self.pattern, self.pattern_type, self.case_sensitive)
        return self


class RuleUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=128)
    description: Optional[str] = Field(None, min_length=5, max_length=2000)
    category: Optional[str] = None
    pattern_type: Optional[str] = None
    pattern: Optional[str] = Field(None, min_length=1, max_length=1000)
    severity: Optional[str] = None
    weight: Optional[float] = Field(None, ge=0.1, le=5.0)
    calibrated_precision: Optional[float] = Field(None, ge=0.0, le=1.0)
    train_attack_hits: Optional[int] = Field(None, ge=0)
    train_benign_hits: Optional[int] = Field(None, ge=0)
    enabled: Optional[bool] = None
    case_sensitive: Optional[bool] = None

    @field_validator("category")
    @classmethod
    def _check_category(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        val = v.upper()
        if val not in _VALID_CATEGORIES:
            raise ValueError(f"Invalid category '{v}'.")
        return val

    @field_validator("pattern_type")
    @classmethod
    def _check_pattern_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        val = v.lower()
        if val not in _VALID_PATTERN_TYPES:
            raise ValueError(f"Invalid pattern_type '{v}'.")
        return val

    @field_validator("severity")
    @classmethod
    def _check_severity(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        val = v.upper()
        if val not in _VALID_SEVERITIES:
            raise ValueError(f"Invalid severity '{v}'.")
        return val


class RuleResponse(BaseModel):
    id: int
    rule_code: str
    name: str
    description: str
    category: str
    pattern_type: str
    pattern: Optional[str] = None
    severity: str
    weight: float
    calibrated_precision: Optional[float] = None
    train_attack_hits: int = 0
    train_benign_hits: int = 0
    enabled: bool
    case_sensitive: bool
    created_by: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RuleTestRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=10000)
    pattern_type: str
    pattern: str = Field(..., min_length=1, max_length=1000)
    case_sensitive: bool = False

    @field_validator("pattern_type")
    @classmethod
    def _check_pattern_type(cls, v: str) -> str:
        val = v.lower()
        if val not in _VALID_PATTERN_TYPES:
            raise ValueError(f"Invalid pattern_type '{v}'.")
        return val

    @model_validator(mode="after")
    def _check_regex(self):
        validate_rule_regex(self.pattern, self.pattern_type, self.case_sensitive)
        return self


class RuleTestResponse(BaseModel):
    matched: bool
    matched_text: Optional[str] = None
    latency_ms: float
