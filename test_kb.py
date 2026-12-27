"""Optional integration checks for 机器人学笔记 v0.1 (4,537 pages)."""

import asyncio
import base64
from contextlib import closing
import hashlib
import json
import subprocess
import sys
import time
from urllib.parse import quote
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from search import connect, context, lookup
from terms import ROOT, PDF, DB, LIMIT

PAGE_TARGET = quote(PDF.as_posix(), safe="/:")


def check_local():
    with closing(connect()) as db:
        assert db.execute("pragma quick_check").fetchone() == ("ok",)
        assert db.execute("select count(*) from pages where length(body)>0").fetchone() == (4537,)
        with PDF.open("rb") as f:
            assert (
                db.execute("select val from meta where key='sha256'").fetchone()[0]
                == hashlib.file_digest(f, "sha256").hexdigest()
            )
        print("chunks", db.execute("select count(*) from chunks").fetchone()[0])
    for q, expected in [
        ("机械臂伸直后有个方向动不了", "109.1"),
        ("Delta 并联机器人 逆运动学", "110.2"),
        ("如何推导卡尔曼滤波", "卡尔曼"),
        ("SLAM 回环检测", "回环检测"),
        ("手眼标定 AX=XB", "手眼标定"),
    ]:
        hits = lookup(q, 3)
        assert any(expected in h[1] for h in hits), q
        print(q, hits[0][0])
    for s in [
        "今天天气如何",
        "[no-kb] 机器人逆运动学",
        "帮我格式化 README",
        "不要查书，写机械臂测试",
        "<environment_context>机器人</environment_context>测试",
    ]:
        assert not context(s), s
    assert context("Delta 机械臂的逆解") and context("机器人")
    assert not context("[no-kb]" + "字" * 1700 + "机器人")
    assert lookup("式 (109.3)", 1)[0][0] == 2630
    assert "PDF 2630 " in context("请解释公式（109.3）")
    assert f"]({PAGE_TARGET}#page=2630)" in context("请解释公式（109.3）")
    for prompt in ["机械臂伸直后为什么动不了？", "晚饭怎么做"]:
        t = time.monotonic()
        r = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "-X", "utf8", str(ROOT / "hook.py")],
            input=json.dumps(
                {"hook_event_name": "UserPromptSubmit", "prompt": prompt}, ensure_ascii=False
            ).encode(),
            capture_output=True,
            check=True,
            timeout=5,
        )
        if "机械臂" in prompt:
            out = json.loads(r.stdout)["hookSpecificOutput"]
            assert out["hookEventName"] == "UserPromptSubmit"
            ctx = out["additionalContext"]
            assert "109.1" in ctx and 1 <= ctx.count(PAGE_TARGET) <= 2
            # A long, URL-encoded checkout path should not count against the excerpt budget.
            assert len(ctx.replace(PAGE_TARGET, "")) < 900
        else:
            assert not r.stdout.strip()
        print("Hook", prompt, round(1000 * (time.monotonic() - t)), "ms")
    size = PDF.stat().st_size + DB.stat().st_size
    print("MiB", round(size / 2**20, 2))
    assert size < LIMIT


async def check_mcp():
    params = StdioServerParameters(
        command=sys.executable, args=["-E", "-s", "-B", "-X", "utf8", str(ROOT / "server.py")]
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tool_names = [t.name for t in (await s.list_tools()).tools]
            print("MCP", tool_names)
            hits = await s.call_tool("search_book", {"query": "机械臂伸直为什么动不了", "limit": 2})
            assert not hits.isError and "109.1" in hits.content[0].text
            assert PAGE_TARGET + "#page=" in hits.content[0].text
            result = await s.call_tool("read_page", {"page": 2630})
            assert "109.3" in result.content[0].text
            assert f"]({PAGE_TARGET}#page=2630)" in result.content[0].text
            result = await s.call_tool("page_image", {"page": 2630, "region": "bottom"})
            assert not result.isError
            data = base64.b64decode(result.content[0].data)
            assert data.startswith(b"\x89PNG")
            print("PNG bytes", len(data))
            assert (await s.call_tool("read_page", {"page": 0})).isError


@unittest.skipUnless(PDF.exists() and DB.exists(), "Requires the v0.1 book and its local index")
class BookIntegration(unittest.TestCase):
    def test_local(self):
        check_local()

    def test_mcp(self):
        asyncio.run(asyncio.wait_for(check_mcp(), timeout=40))


if __name__ == "__main__":
    unittest.main(verbosity=2)
