"""Offline Chinese script conversion without platform APIs.

The traditional -> simplified table in chinese_map.py was generated from the
Windows zh-CN NLS mapping at build time, so the macOS build behaves the same.
"""
import re
from chinese_map import PAIRS

_CJK = re.compile(r"[一-鿿]")
_KANA_HANGUL = re.compile(r"[ぁ-ヿ가-힣]")
_TABLE = str.maketrans({PAIRS[i]: PAIRS[i + 1] for i in range(0, len(PAIRS), 2)})


def simplified(text, language=None):
    if not _CJK.search(text):
        return text
    if language and not language.lower().startswith(("zh", "cmn", "yue")):
        return text
    if not language and _KANA_HANGUL.search(text):
        return text
    return text.translate(_TABLE)
