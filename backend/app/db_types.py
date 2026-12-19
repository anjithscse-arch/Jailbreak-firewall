"""Custom SQLAlchemy column types."""

from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    """Store timestamps normalized to UTC and always return timezone-aware UTC datetimes.

    SQLite has no native timezone-aware datetime storage, so values are converted
    to UTC and persisted as naive UTC timestamps (matching existing rows). Other
    dialects receive timezone-aware UTC datetime values.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            dt_utc = value.replace(tzinfo=timezone.utc)
        else:
            dt_utc = value.astimezone(timezone.utc)
        if dialect.name == "sqlite":
            return dt_utc.replace(tzinfo=None)
        return dt_utc

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
