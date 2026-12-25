# -*- coding: utf-8 -*-
"""شبیه‌سازی کلیکِ کند و بعد «بازگشت».

بدون صف، ویرایشِ دیرِ کلیکِ اول صفحه را به همان مرحله برمی‌گرداند.
با UserCallbackGate و شمارهٔ کلیک، بازگشت آخرین تصویرِ صفحه است.
"""
import asyncio
import unittest

from cianet.cb_gate import UserCallbackGate


class _Event:
    def __init__(self, uid, name):
        self.sender_id = uid
        self.name = name
        self.screen = None
        self.answers = 0

    async def edit(self, text, **kwargs):
        await asyncio.sleep(0.01)
        self.screen.append(text)

    async def answer(self, *args, **kwargs):
        self.answers += 1

    async def respond(self, text, **kwargs):
        self.screen.append("respond:" + text)


async def _dispatch(bot, event, slow=False):
    """همان ترتیبِ callback_h: شماره، قفل، لغوِ نقاشیِ کهنه، بعد کار."""
    uid = event.sender_id
    if id(event) not in bot["inflight"]:
        bot["ticket"][uid] = bot["ticket"].get(uid, 0) + 1
        ticket = bot["ticket"][uid]
        async with bot["gate"].hold(uid):
            if bot["ticket"].get(uid) != ticket:
                await event.answer()
                return
            bot["inflight"].add(id(event))
            orig = event.edit

            async def guarded(*args, **kwargs):
                if bot["ticket"].get(uid) != ticket:
                    return None
                return await orig(*args, **kwargs)

            event.edit = guarded
            try:
                await _body(bot, event, slow)
            finally:
                bot["inflight"].discard(id(event))
                event.edit = orig


async def _body(bot, event, slow):
    await asyncio.sleep(0.05 if slow else 0.01)
    if event.name != "back":
        bot["nav"].append(event.name)
    else:
        if bot["nav"]:
            bot["nav"].pop()
    page = bot["nav"][-1] if bot["nav"] else "home"
    await event.edit(page)


class CallbackRaceTest(unittest.TestCase):
    def test_late_click_does_not_cover_back(self):
        screen = []

        async def scenario(use_gate: bool):
            screen.clear()
            bot = {
                "gate": UserCallbackGate(),
                "inflight": set(),
                "ticket": {},
                "nav": ["home"],
            }
            slow = _Event(7, "plans")
            back = _Event(7, "back")
            slow.screen = screen
            back.screen = screen

            async def raw(event, slow_click):
                await asyncio.sleep(0.05 if slow_click else 0.01)
                if event.name != "back":
                    bot["nav"].append(event.name)
                elif bot["nav"]:
                    bot["nav"].pop()
                page = bot["nav"][-1] if bot["nav"] else "home"
                await event.edit(page)

            async def run():
                if use_gate:
                    await asyncio.gather(
                        _dispatch(bot, slow, slow=True),
                        _click_later(bot, back),
                    )
                else:
                    await asyncio.gather(
                        raw(slow, True),
                        _click_later_raw(bot, back),
                    )
                return list(screen), list(bot["nav"])

            return await run()

        async def _click_later(bot, event):
            await asyncio.sleep(0.02)
            await _dispatch(bot, event, slow=False)

        async def _click_later_raw(bot, event):
            await asyncio.sleep(0.02)
            await asyncio.sleep(0.01)
            if bot["nav"]:
                bot["nav"].pop()
            page = bot["nav"][-1] if bot["nav"] else "home"
            await event.edit(page)

        broken, broken_nav = asyncio.run(scenario(False))
        fixed, fixed_nav = asyncio.run(scenario(True))
        self.assertEqual(broken[-1], "plans")
        self.assertEqual(fixed[-1], "home")
        self.assertEqual(fixed_nav, ["home"])
        self.assertNotEqual(broken_nav[-1], "home")

    def test_reenter_same_task_does_not_deadlock(self):
        async def run():
            gate = UserCallbackGate()
            seen = []

            async def outer():
                async with gate.hold(1):
                    seen.append("out")
                    async with gate.hold(1):
                        seen.append("in")

            await asyncio.wait_for(outer(), timeout=1)
            return seen

        self.assertEqual(asyncio.run(run()), ["out", "in"])

    def test_other_user_is_not_queued(self):
        async def run():
            gate = UserCallbackGate()
            order = []

            async def user_a():
                async with gate.hold(1):
                    order.append("a1")
                    await asyncio.sleep(0.05)
                    order.append("a2")

            async def user_b():
                await asyncio.sleep(0.01)
                async with gate.hold(2):
                    order.append("b")

            await asyncio.gather(user_a(), user_b())
            return order

        order = asyncio.run(run())
        self.assertLess(order.index("b"), order.index("a2"))


if __name__ == "__main__":
    unittest.main()
