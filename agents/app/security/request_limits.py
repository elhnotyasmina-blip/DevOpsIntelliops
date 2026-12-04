"""Protection contre les corps HTTP excessivement volumineux."""

from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect


async def read_bounded_body(
    request: Request,
    max_bytes: int,
) -> bytes:
    """Lit progressivement un corps HTTP dans une limite définie."""

    if max_bytes <= 0:
        raise ValueError("Body size limit must be positive")

    # 1. Vérification de la taille déclarée.
    content_lengths = request.headers.getlist("Content-Length")

    if len(content_lengths) > 1:
        raise HTTPException(
            status_code=400,
            detail="Invalid Content-Length",
        )

    declared_length: int | None = None

    if content_lengths:
        value = content_lengths[0]

        if not value.isascii() or not value.isdecimal():
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length",
            )

        # Comparaison avant conversion pour éviter les entiers
        # excessivement longs.
        normalized = value.lstrip("0") or "0"
        limit = str(max_bytes)

        if (
            len(normalized) > len(limit)
            or (
                len(normalized) == len(limit)
                and normalized > limit
            )
        ):
            raise HTTPException(
                status_code=413,
                detail="Request body too large",
            )

        declared_length = int(normalized)

    # 2. Lecture progressive du corps réel.
    body = bytearray()

    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="Request body too large",
                )

            body.extend(chunk)

    except ClientDisconnect:
        raise HTTPException(
            status_code=400,
            detail="Incomplete request body",
        ) from None

    # 3. Vérification de la cohérence de la taille.
    if (
        declared_length is not None
        and len(body) != declared_length
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid request body length",
        )

    return bytes(body)
