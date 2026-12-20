"""Startup security configuration checks (never logs or returns secret values)."""

from typing import List, Optional, Tuple

KNOWN_PLACEHOLDER_JWT_SECRETS = {
    "change-this-super-secret-key-in-production-minimum-32-chars-entropy",
    "change-this-super-secret-key-for-prod-deployment",
    "replace_with_strong_random_secret",
}
PLACEHOLDER_PREFIXES = ("replace_with", "change-this")
PLACEHOLDER_SUBSTRINGS = ("your-secret", "changeme")
MIN_JWT_SECRET_LENGTH = 32
MIN_JWT_UNIQUE_CHARS = 12
MIN_ADMIN_PASSWORD_BYTES = 12
MAX_ADMIN_PASSWORD_BYTES = 72


def validate_admin_password_bytes(password: str) -> Optional[str]:
    """Validate bcrypt-safe UTF-8 byte length for an administrator password."""
    byte_len = len(password.encode("utf-8"))
    if byte_len < MIN_ADMIN_PASSWORD_BYTES or byte_len > MAX_ADMIN_PASSWORD_BYTES:
        return (
            f"ADMIN_PASSWORD must be between {MIN_ADMIN_PASSWORD_BYTES} and "
            f"{MAX_ADMIN_PASSWORD_BYTES} UTF-8 bytes (got {byte_len})."
        )
    return None


def validate_security_settings(settings) -> Tuple[List[str], List[str]]:
    """Validate security-critical settings and return (errors, warnings).

    Messages never include secret values.
    """
    errors: List[str] = []
    warnings: List[str] = []
    is_prod = settings.is_production

    jwt_secret = getattr(settings, "JWT_SECRET_KEY", "") or ""
    lower_secret = jwt_secret.strip().lower()
    is_placeholder = (
        lower_secret in KNOWN_PLACEHOLDER_JWT_SECRETS
        or lower_secret.startswith(PLACEHOLDER_PREFIXES)
        or any(sub in lower_secret for sub in PLACEHOLDER_SUBSTRINGS)
    )
    if is_placeholder:
        msg = "JWT_SECRET_KEY is using a known placeholder value; set a strong random secret."
        if is_prod:
            errors.append(msg)
        else:
            warnings.append(msg)
    elif len(jwt_secret) < MIN_JWT_SECRET_LENGTH:
        msg = f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters long."
        if is_prod:
            errors.append(msg)
        else:
            warnings.append(msg)
    elif len(set(jwt_secret)) < MIN_JWT_UNIQUE_CHARS:
        msg = (
            f"JWT_SECRET_KEY is too weak (fewer than {MIN_JWT_UNIQUE_CHARS} unique characters); "
            "set a strong random secret."
        )
        if is_prod:
            errors.append(msg)
        else:
            warnings.append(msg)

    admin_password = getattr(settings, "ADMIN_PASSWORD", "") or ""
    if not admin_password:
        if is_prod:
            errors.append("ADMIN_PASSWORD must be set in production.")
    else:
        pw_error = validate_admin_password_bytes(admin_password)
        if pw_error:
            errors.append(pw_error)

    if bool(getattr(settings, "DEBUG", False)) and is_prod:
        warnings.append("DEBUG is true in production; set DEBUG=false.")

    return errors, warnings
