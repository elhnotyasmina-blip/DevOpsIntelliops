import pytest

from app.inbox_outbox.retry import compute_retry_delay


@pytest.mark.parametrize(
    ("attempts", "expected"),
    [
        (1, 10),
        (2, 20),
        (3, 40),
        (4, 80),
        (5, 160),
        (6, 300),
        (100, 300),
    ],
)
def test_exponential_retry_delay(
    attempts: int,
    expected: int,
) -> None:
    assert compute_retry_delay(attempts) == expected


@pytest.mark.parametrize("attempts", [0, -1])
def test_invalid_attempts(attempts: int) -> None:
    with pytest.raises(ValueError):
        compute_retry_delay(attempts)


@pytest.mark.parametrize(
    ("base", "maximum"),
    [(0, 300), (-1, 300), (10, 5)],
)
def test_invalid_configuration(
    base: int,
    maximum: int,
) -> None:
    with pytest.raises(ValueError):
        compute_retry_delay(
            1,
            base_seconds=base,
            max_seconds=maximum,
        )


def test_custom_retry_configuration() -> None:
    assert compute_retry_delay(
        3,
        base_seconds=5,
        max_seconds=60,
    ) == 20