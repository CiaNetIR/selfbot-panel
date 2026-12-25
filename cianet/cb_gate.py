# -*- coding: utf-8 -*-
"""صفِ کلیکِ هر کاربر.

تلگرام هر دکمه را در یک تسک جدا می‌دهد. اگر ساختِ یک صفحه چند ثانیه طول
بکشد و کاربر وسطش «بازگشت» بزند، ویرایشِ دیرِ همان کلیک، صفحه‌ای را که
بازگشت نشان داده بود دوباره با همان مرحله عوض می‌کند و کاربر همان‌جا
می‌ماند. این قفل کلیک‌های یک کاربر را پشت‌سرهم می‌کند؛ بازگشت آخرین
نویسنده‌ی صفحه است. ورودِ دوباره از همان تسک (بازگشتِ تو در تو) قفل
نمی‌شود.
"""
import asyncio
from contextlib import asynccontextmanager


class UserCallbackGate:
    def __init__(self):
        self._locks: dict = {}
        self._owner: dict = {}
        self._depth: dict = {}

    def _lock(self, user_id: int) -> asyncio.Lock:
        lock = self._locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[user_id] = lock
        return lock

    @asynccontextmanager
    async def hold(self, user_id: int):
        task = asyncio.current_task()
        if self._owner.get(user_id) is task:
            self._depth[user_id] = self._depth.get(user_id, 0) + 1
            try:
                yield
            finally:
                self._depth[user_id] -= 1
            return
        lock = self._lock(user_id)
        await lock.acquire()
        self._owner[user_id] = task
        self._depth[user_id] = 1
        try:
            yield
        finally:
            self._depth.pop(user_id, None)
            self._owner.pop(user_id, None)
            lock.release()
