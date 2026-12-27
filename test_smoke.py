"""End-to-end checks with a synthetic PDF. No book, client config or model key required."""

import asyncio
import base64
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import pymupdf
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class SmokeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="robotics kb ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("build.py", "search.py", "terms.py", "server.py", "cite.py"):
            shutil.copyfile(Path(__file__).with_name(name), self.root / name)

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", *args],
            cwd=self.root,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=40,
        )

    def test_stdio_and_citation(self):
        with pymupdf.open() as book:
            for text in ("Wheel encoder", "Robot calibration", "Gripper adjustment"):
                book.new_page().insert_text((60, 80), text)
            book.save(self.root / "book.pdf")
        built = self.run_cli("build.py")
        self.assertEqual(built.returncode, 0, built.stderr)
        asyncio.run(asyncio.wait_for(self.check_tools(), timeout=45))
        cited = self.run_cli("cite.py", "2")
        self.assertEqual(cited.returncode, 0, cited.stderr)
        with pymupdf.open(self.root / "pages" / "2.pdf") as page:
            self.assertEqual(len(page), 1)
            self.assertIn("Robot calibration", page[0].get_text())

    async def check_tools(self):
        params = StdioServerParameters(
            command=sys.executable, args=["-X", "utf8", str(self.root / "server.py")]
        )
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual(
                    {t.name for t in tools}, {"search_book", "read_page", "page_image"}
                )
                self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                match = await session.call_tool("search_book", {"query": "calibration", "limit": 1})
                self.assertFalse(match.isError)
                self.assertIn("book.pdf#page=2", match.content[0].text)
                self.assertIn("robotics%20kb%20", match.content[0].text)
                page = await session.call_tool("read_page", {"page": 2})
                self.assertIn("Robot calibration", page.content[0].text)
                image = await session.call_tool("page_image", {"page": 2, "region": "top"})
                self.assertFalse(image.isError)
                self.assertTrue(base64.b64decode(image.content[0].data).startswith(b"\x89PNG"))
                self.assertTrue((await session.call_tool("read_page", {"page": 4})).isError)
                self.assertTrue((await session.call_tool("page_image", {"page": 0})).isError)

    def test_failed_build_preserves_previous_index(self):
        target = self.root / "book.sqlite3"
        target.write_bytes(b"previous")
        with pymupdf.open() as blank:
            blank.new_page()
            blank.save(self.root / "book.pdf")
        attempted = self.run_cli("build.py")
        self.assertNotEqual(attempted.returncode, 0)
        self.assertIn("No searchable text", attempted.stderr)
        self.assertEqual(target.read_bytes(), b"previous")
        self.assertFalse((self.root / "building.sqlite3").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
