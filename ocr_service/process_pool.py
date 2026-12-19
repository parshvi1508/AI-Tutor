import asyncio
import logging
import multiprocessing
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class TerminableProcessPool:
    """A single-worker subprocess pool that a hung OCR call can actually be
    killed from, unlike concurrent.futures.ProcessPoolExecutor.

    Copied from src/api/deps.py's _TerminableProcessPool rather than imported:
    this service deliberately does not depend on src.api.deps (which requires
    DATABASE_URL/REDIS_URL/LLM_API_KEY/JWT_SECRET to even import), and the
    class itself has no dependency beyond the standard library.
    """

    def __init__(self) -> None:
        self._pool = multiprocessing.get_context("spawn").Pool(processes=1)
        self._wait_executor = ThreadPoolExecutor(max_workers=1)

    def _recycle(self) -> None:
        self._pool.terminate()
        self._pool.join()
        self._pool = multiprocessing.get_context("spawn").Pool(processes=1)

    async def run(self, fn: Callable[..., _T], args: tuple, timeout: float) -> _T:
        loop = asyncio.get_running_loop()
        async_result = self._pool.apply_async(fn, args)
        try:
            result: _T = await loop.run_in_executor(self._wait_executor, async_result.get, timeout)
            return result
        except multiprocessing.TimeoutError as exc:
            logger.error("OCR worker exceeded %ss; killing and restarting its subprocess", timeout)
            self._recycle()
            raise TimeoutError(f"OCR extraction exceeded {timeout}s") from exc
