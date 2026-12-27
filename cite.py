"""Export only pages explicitly cited in clients that ignore PDF fragments."""

import argparse
from urllib.parse import quote
import pymupdf
from terms import PDF, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", nargs="+", type=int)
    pages = list(dict.fromkeys(parser.parse_args().pages))
    with pymupdf.open(PDF) as book:
        if any(n < 1 or n > len(book) for n in pages):
            parser.error(f"Choose PDF pages from 1 to {len(book)}")
        directory = ROOT / "pages"
        directory.mkdir(exist_ok=True)
        for n in pages:
            dest = directory / f"{n}.pdf"
            if not dest.exists():
                with pymupdf.open() as out:
                    out.insert_pdf(book, from_page=n - 1, to_page=n - 1, links=False, annots=False)
                    out.save(dest, garbage=4, deflate=True)
            with pymupdf.open(dest) as check:
                if len(check) != 1 or check[0].get_text() != book[n - 1].get_text():
                    raise ValueError(f"Page verification failed for {dest}")
            print(f"[PDF {n}]({quote(dest.as_posix(),safe='/:')})")


if __name__ == "__main__":
    main()
