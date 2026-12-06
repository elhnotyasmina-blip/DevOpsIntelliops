def compute_retry_delay(
    attempts: int,
    *,
    base_seconds: int = 10,
    max_seconds: int = 300,
) -> int:
    """Compute a bounded exponential retry delay."""
    if attempts < 1:
        raise ValueError("Attempts must be positive")

    if base_seconds <= 0 or max_seconds < base_seconds:
        raise ValueError("Invalid retry delay configuration")

    delay = base_seconds

    for _ in range(attempts - 1):
        delay = min(delay * 2, max_seconds)

        if delay == max_seconds:
            break

    return delay