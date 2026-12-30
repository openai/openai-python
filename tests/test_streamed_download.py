from pathlib import Path
from collections.abc import Iterator, AsyncIterator

import httpx2
import pytest

from openai import OpenAI, AsyncOpenAI


def _parts(case: str) -> Iterator[bytes]:
    if case == "early":
        raise httpx2.ReadError("interrupted")
    if case == "buffered":
        yield b"abc"
        raise httpx2.ReadError("interrupted")
    if case == "empty":
        return
    yield b"first"
    if case == "late":
        raise httpx2.ReadError("interrupted")
    yield b"second"


@pytest.mark.parametrize("case", ["early", "buffered", "late", "empty", "retry"])
def test_download_first_read(tmp_path: Path, case: str) -> None:
    dest = tmp_path / "result"
    dest.write_bytes(b"previous")
    transport = httpx2.MockTransport(lambda _: httpx2.Response(200, content=_parts(case)))
    with OpenAI(api_key="fake", http_client=httpx2.Client(transport=transport)) as client:
        with client.files.with_streaming_response.content("file-test") as response:
            if case in ("early", "buffered", "late"):
                with pytest.raises(httpx2.ReadError, match="interrupted"):
                    response.stream_to_file(dest, chunk_size=8 if case == "buffered" else None)
                assert dest.read_bytes() == (b"first" if case == "late" else b"previous")
            else:
                if case == "retry":
                    with pytest.raises(FileNotFoundError):
                        response.stream_to_file(tmp_path / "missing" / "out")
                response.stream_to_file(dest)
                assert dest.read_bytes() == (b"" if case == "empty" else b"firstsecond")


@pytest.mark.parametrize("case", ["early", "buffered", "late", "empty", "retry"])
@pytest.mark.asyncio
async def test_async_download_first_read(tmp_path: Path, case: str) -> None:
    async def parts() -> AsyncIterator[bytes]:
        for chunk in _parts(case):
            yield chunk

    dest = tmp_path / "result"
    dest.write_bytes(b"previous")
    transport = httpx2.MockTransport(lambda _: httpx2.Response(200, content=parts()))
    async with AsyncOpenAI(api_key="fake", http_client=httpx2.AsyncClient(transport=transport)) as client:
        async with client.files.with_streaming_response.content("file-test") as response:
            if case in ("early", "buffered", "late"):
                with pytest.raises(httpx2.ReadError, match="interrupted"):
                    await response.stream_to_file(dest, chunk_size=8 if case == "buffered" else None)
                assert dest.read_bytes() == (b"first" if case == "late" else b"previous")
            else:
                if case == "retry":
                    with pytest.raises(FileNotFoundError):
                        await response.stream_to_file(tmp_path / "missing" / "out")
                await response.stream_to_file(dest)
                assert dest.read_bytes() == (b"" if case == "empty" else b"firstsecond")
