"""Read a byte stream up to its caller's size limit."""

from collections.abc import AsyncIterable


async def read_body(
    chunks: AsyncIterable[bytes], limit: int, error: Exception, exact: int | None = None
) -> bytearray:
    if exact is not None and exact > limit:
        raise error
    body = bytearray()
    async for chunk in chunks:
        if len(body) + len(chunk) > limit:
            raise error
        body.extend(chunk)
    if exact is not None and len(body) != exact:
        raise ValueError("truncated reply")
    return body
