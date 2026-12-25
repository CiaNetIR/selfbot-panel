# -*- coding: utf-8 -*-
"""نرمال‌سازی دستورهای متنی سلف — بدون وابستگی به Telethon تا قابل تست باشد."""
import re

_INVISIBLE = ("\u200c", "\u200b", "\u200d", "\ufeff")


def normalize_self_command(text: str) -> str:
    """فاصله‌های اضافه، NBSP و نویسه‌های نامرئی را برمی‌دارد.

    دستورها در سلف با تطبیق کامل متن کار می‌کنند. «سلف روشن » یا
    «حذف  5» (دو فاصله) قبلاً هیچ شاخه‌ای را نمی‌گرفت و بی‌صدا رد می‌شد.
    """
    if not text:
        return ""
    for ch in _INVISIBLE:
        text = text.replace(ch, "")
    text = text.replace("\u00a0", " ").strip()
    return re.sub(r"[ \t]+", " ", text)


def group_command_allowed(text: str, exact_safe: frozenset) -> bool:
    """دستورهای مجاز در گروه/کانال.

    «حذف» و «انتخاب تبچی» فقط با شکل دقیق‌شان (یا یک عدد) مجازند.
    startswith قبلی جمله‌هایی مثل «حذف نکن» را هم از گیت گروه رد می‌کرد.
    """
    if text in exact_safe:
        return True
    if re.fullmatch(r"حذف( \d+)?", text):
        return True
    if re.fullmatch(r"انتخاب تبچی( \d+)?", text):
        return True
    return False
