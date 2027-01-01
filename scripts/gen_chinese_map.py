"""Generate the traditional -> simplified character table for the macOS build.

Run on Windows (uses LCMapStringEx). Output: ../chinese_map.py with PAIRS, a flat
string of two-character groups: traditional char followed by its simplified form.
"""
import ctypes
from pathlib import Path

LCMAP_SIMPLIFIED_CHINESE = 0x02000000
kernel = ctypes.windll.kernel32


def simplify(ch):
    size = kernel.LCMapStringEx("zh-CN", LCMAP_SIMPLIFIED_CHINESE, ch, 1, None, 0, None, None, 0)
    if not size:
        raise ctypes.WinError()
    out = ctypes.create_unicode_buffer(size)
    if not kernel.LCMapStringEx("zh-CN", LCMAP_SIMPLIFIED_CHINESE, ch, 1, out, size, None, None, 0):
        raise ctypes.WinError()
    return out.value


pairs = []
for code in range(0x3400, 0xA000):
    ch = chr(code)
    simple = simplify(ch)
    if len(simple) == 1 and simple != ch:
        pairs.append(ch + simple)

body = "".join(pairs)
target = Path(__file__).resolve().parent.parent / "chinese_map.py"
rows = [body[i:i + 100] for i in range(0, len(body), 100)]
content = (
    '"""Traditional -> simplified pairs generated from Windows NLS (zh-CN)."""\n'
    "PAIRS = (\n" + "".join(f'    "{row}"\n' for row in rows) + ")\n"
)
target.write_text(content, encoding="utf-8")
print(f"{len(pairs)} mappings -> {target}")
