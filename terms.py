"""Shared text normalization. The query path needs only the standard library and NumPy."""

import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PDF = ROOT / "book.pdf"
DB = ROOT / "book.sqlite3"
LIMIT = 512 * 1024**2
TOKEN = re.compile(r"[a-z][a-z0-9_+-]{0,32}|\d{1,3}\.\d{1,3}|[\u3400-\u9fff]+")
STOP = set(
    "什么 为什么 能不 有没有 怎么 如何 这个 这些 那个 一下 具体 一个 解释 帮我 就是 可以 是什 原因 问题 请问 这样 能够 哪些 时候 那么 有没有 有没有 需要 知道 感觉 一直 这里 但是 我们 我的 是否 哪个 不能 不会 现在 还是 的话 这个 相关 一种 进行 一些 方法 这个 发生 the and you for with this why how can what in of at to".split()
)


def norm(text):
    return unicodedata.normalize("NFKC", text).lower()


def tokens(text):
    for m in TOKEN.finditer(norm(text)):
        word = m.group()
        if word[0] < "\u3400":
            if len(word) >= 2 and word not in STOP:
                yield word
        else:
            for i in range(len(word) - 1):
                pair = word[i : i + 2]
                if pair not in STOP:
                    yield pair
