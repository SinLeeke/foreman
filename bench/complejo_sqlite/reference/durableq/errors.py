class QueueError(Exception):
    """Base class for domain errors."""


class InvalidArgument(QueueError, ValueError):
    """An argument violates the public contract."""


class IdempotencyConflict(QueueError):
    """The key already identifies a job with a different payload."""


class SchemaError(QueueError):
    """The database has an unsupported schema version."""
