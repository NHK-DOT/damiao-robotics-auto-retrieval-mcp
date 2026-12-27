"""Build a bounded, self-contained BM25 and latent semantic index."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "3"
os.environ["MKL_NUM_THREADS"] = "3"
from collections import Counter
import hashlib
import re
import shutil
import sqlite3
import time

import numpy as np
import pymupdf
from scipy.sparse import csr_matrix
from terms import ROOT, PDF, DB, LIMIT, tokens


def pages(book):
    outline = [x for x in book.get_toc() if x[2] > 0]
    path = {}
    for num, page in enumerate(book, 1):
        entries = []
        while outline and outline[0][2] <= num:
            level, name, p = outline.pop(0)
            path = {k: v for k, v in path.items() if k < level}
            path[level] = name.strip()
            if p == num:
                entries.append(name.strip())
        raw = page.get_text().splitlines()
        printed = (
            raw[-1].strip() if raw and re.fullmatch(r"\d+|[ivxlcdm]+", raw[-1].strip()) else ""
        )
        clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", "\n".join(raw))
        title = " / ".join(dict.fromkeys([*list(path.values())[-2:], *entries])) or "机器人学笔记"
        yield num, printed, title, clean.strip()


def chunks(text):
    a = 0
    while a < len(text):
        b = len(text)
        if b - a > 940:
            b = max(text.rfind("。", a + 530, a + 830), text.rfind("\n", a + 530, a + 830))
            b = b + 1 if b > 0 else a + 800
        yield text[a:b]
        if b == len(text):
            break
        a = b - 95


def latent(X, rank=128):
    # Randomized truncated SVD of normalized term/document weights, with two power iterations.
    rng = np.random.default_rng(42)
    q = X @ rng.standard_normal((X.shape[1], rank + 16), dtype=np.float32)
    for _ in range(2):
        q = np.linalg.qr(q, mode="reduced")[0]
        q = X @ (X.T @ q)
    q = np.linalg.qr(q, mode="reduced")[0]
    b = X.T @ q
    w, v = np.linalg.eigh(b.T @ b)
    basis = (b @ v[:, -rank:]) / np.sqrt(np.maximum(w[-rank:], 1e-7))
    docs = X @ basis
    docs /= np.maximum(np.linalg.norm(docs, axis=1, keepdims=True), 1e-8)
    return basis, docs


def build():
    if not PDF.is_file():
        raise SystemExit("Place your own copy of the notes beside build.py as book.pdf.")
    stage = ROOT / "building.sqlite3"
    if stage.exists():
        raise SystemExit("Existing staging file, check before rebuilding")
    # Only count knowledge-base data. A local virtualenv can exceed the entire data budget.
    used = sum(x.stat().st_size for x in (PDF, DB) if x.is_file())
    used += sum(x.stat().st_size for x in (ROOT / "pages").glob("*.pdf"))
    budget = min(LIMIT - used - 2**20, shutil.disk_usage(ROOT).free - 256 * 2**20)
    if budget < 80 * 2**20:
        raise SystemExit("Insufficient space for a safe staged rebuild")
    db = sqlite3.connect(stage)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute(f"PRAGMA max_page_count={budget//4096}")
    db.executescript(
        """
    CREATE TABLE pages(page INTEGER PRIMARY KEY,label TEXT,title TEXT,body TEXT);
    CREATE TABLE chunks(id INTEGER PRIMARY KEY,page INTEGER,body TEXT);
    CREATE TABLE terms(term TEXT PRIMARY KEY,idf REAL,post BLOB,vec BLOB) WITHOUT ROWID;
    CREATE TABLE meta(key TEXT PRIMARY KEY,val);
    """
    )
    vocab, indices, freqs, starts = {}, [], [], [0]
    t = time.monotonic()
    try:
        with pymupdf.open(PDF) as book:
            for page, label, title, body in pages(book):
                db.execute("INSERT INTO pages VALUES(?,?,?,?)", (page, label, title, body))
                if len(book) == 4537 and 2 <= page <= 51:
                    continue  # The long table of contents is available via direct page reads.
                for part in chunks(body):
                    counts = Counter(tokens(part))
                    if not counts:
                        continue
                    counts.update(tokens(title + " " + title))
                    db.execute("INSERT INTO chunks VALUES(?,?,?)", (len(starts) - 1, page, part))
                    for term, n in counts.items():
                        indices.append(vocab.setdefault(term, len(vocab)))
                        freqs.append(n)
                    starts.append(len(indices))
                if page % 500 == 0:
                    print(
                        "PDF",
                        page,
                        "chunks",
                        len(starts) - 1,
                        round(time.monotonic() - t, 2),
                        flush=True,
                    )
        n = len(starts) - 1
        if not n:
            raise ValueError("No searchable text. Use a text PDF, not an image-only scan.")
        A = csr_matrix(
            (
                np.asarray(freqs, np.float32),
                np.asarray(indices, np.int32),
                np.asarray(starts, np.int32),
            ),
            shape=(n, len(vocab)),
        )
        del indices, freqs
        lengths = np.asarray(A.sum(axis=1)).ravel()
        df = np.bincount(A.indices, minlength=A.shape[1])
        idf = np.log((n + 1) / (df + 0.5)).astype(np.float32)
        A.data = (
            2.2
            * A.data
            / (A.data + np.repeat(0.3 + 0.9 * lengths / lengths.mean(), np.diff(A.indptr)))
        )
        V = np.where((df >= 5) & (df < 0.35 * n))[0]
        X = A[:, V].multiply(idf[V]).tocsr()
        X.data /= np.repeat(
            np.maximum(np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel()), 1e-7),
            np.diff(X.indptr),
        )
        print("SVD", X.shape, flush=True)
        if X.shape[1]:
            basis, docs = latent(X)
        else:
            # Tiny PDFs have no terms meeting the SVD thresholds. Keep BM25 usable.
            basis = np.zeros((0, 1), dtype=np.float32)
            docs = np.zeros((n, 1), dtype=np.float32)
        lookup = dict(zip(V.tolist(), basis.astype("<f2")))
        P = A.tocsc()
        for term, j in vocab.items():
            if n >= 5 and df[j] > 0.65 * n:
                continue
            a, b = P.indptr[j : j + 2]
            post = np.empty((b - a, 2), dtype="<u2" if n < 65536 else "<u4")
            post[:, 0] = P.indices[a:b]
            post[:, 1] = np.round(1000 * P.data[a:b])
            vec = lookup[j].tobytes() if j in lookup else None
            db.execute(
                "INSERT INTO terms VALUES(?,?,?,?)", (term, float(idf[j]), post.tobytes(), vec)
            )
        with PDF.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        metadata = {
            "docvec": docs.astype("<f2").tobytes(),
            "rank": docs.shape[1],
            "n": n,
            "sha256": digest,
        }
        db.executemany("INSERT INTO meta VALUES(?,?)", metadata.items())
        db.commit()
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Index integrity error")
    except BaseException:
        db.close()
        stage.unlink(missing_ok=True)
        raise
    db.close()
    try:
        stage.replace(DB)
    except PermissionError:
        stage.unlink(missing_ok=True)
        raise SystemExit(
            "Cannot replace book.sqlite3. Close active readers and check directory permissions."
        )
    print("OK", n, len(vocab), DB.stat().st_size, round(time.monotonic() - t, 2))


if __name__ == "__main__":
    build()
