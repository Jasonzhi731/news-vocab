"""Collect the per-issue vocab from the foundry news reader into the Words sheet.

Source: foundry-weekly-web/data/en/*.json  ->  news[n].vocab = [[en, zh, "fin"?], ...]
Each word is de-duplicated by make_id() (must match makeId_ in gas/Code.gs).

Usage (use the real interpreter, not the Store stub on PATH):
    python tools/export_vocab.py                 # writes data/words_seed.csv only
    python tools/export_vocab.py --push          # also POSTs upsertWords to the GAS API
        env VOCAB_API_URL   = https://script.google.com/macros/s/.../exec
        env VOCAB_API_TOKEN = the API_TOKEN that setup() printed

Re-running is safe: upsertWords only adds new words, extends first/last_seen and freq,
and never overwrites hand-edited meanings or any SRS progress.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT.parent / "foundry-weekly-web" / "data" / "en"
DEFAULT_OUT = ROOT / "data" / "words_seed.csv"

WORD_COLS = ["id", "word", "meaning_zh", "category", "first_seen", "last_seen", "freq",
             "context_en", "source", "ai_examples", "ai_model", "ai_updated_at", "added_at", "active"]
PERIOD_RE = re.compile(r"_(\d{8})-(\d{8})\.json$")
SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9\"'(])")
CONTEXT_FIELDS = ("title", "summary", "impact", "metric")
CHUNK = 400


def make_id(word: str) -> str:
    return re.sub(r"\s+", " ", word.strip().lower())


def iso(d8: str) -> str:
    return f"{d8[:4]}-{d8[4:6]}-{d8[6:]}"


ABBREV_END = re.compile(
    r"(\b[A-Z]\.|\b(?:Inc|Co|Corp|Ltd|No|vs|Mr|Ms|Dr|St|Jr|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|approx|est)\.)$")


def split_sentences(text: str) -> list[str]:
    """Sentence split that does not break after initials (C.C. Wei, U.S.) or common abbreviations."""
    out: list[str] = []
    for part in SENT_SPLIT.split(text):
        if out and ABBREV_END.search(out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


FIELD_BONUS = {"summary": 15, "impact": 8, "title": 5, "metric": -10}
LEAD_JUNK = re.compile(r"^[\s\-—–•*]*(\(\d+\)\s*)?")


def best_context(news: dict, word: str) -> tuple[int, str]:
    """Best-scoring sentence of one news item that contains the word: (score, sentence)."""
    pat = re.compile(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", re.I)
    best = (-999, "")
    for field in CONTEXT_FIELDS:
        for sent in split_sentences(news.get(field) or ""):
            if not pat.search(sent):
                continue
            sent = LEAD_JUNK.sub("", sent.strip()).strip()
            if not sent:
                continue
            score = FIELD_BONUS.get(field, 0)
            score += 10 if sent[0].isupper() else (-15 if not sent[0].isalnum() else 0)
            score += 5 if sent.endswith(".") else 0
            score += -50 if len(sent) < 40 else (-20 if len(sent) > 280 else 0)
            if len(sent) > 320:
                sent = sent[:317] + "..."
            if score > best[0]:
                best = (score, sent)
    return best


def collect(src: Path) -> list[dict]:
    words: dict[str, dict] = {}
    files = sorted(p for p in glob.glob(str(src / "*.json")) if PERIOD_RE.search(p))
    for path in files:
        start, end = (iso(x) for x in PERIOD_RE.search(path).groups())
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        stem = Path(path).stem
        for no, news in data.get("news", {}).items():
            for entry in news.get("vocab") or []:
                if not entry or not str(entry[0]).strip():
                    continue
                en = str(entry[0]).strip()
                zh = str(entry[1]).strip() if len(entry) > 1 else ""
                tag = entry[2] if len(entry) > 2 else ""
                wid = make_id(en)
                w = words.get(wid)
                if w is None:
                    w = words[wid] = {
                        "id": wid, "word": en, "meaning_zh": zh, "category": "",
                        "first_seen": start, "last_seen": end, "freq": 0,
                        "context_en": "", "source": f"{stem}#{no}", "_score": -999,
                    }
                w["freq"] += 1
                w["first_seen"] = min(w["first_seen"], start)
                w["last_seen"] = max(w["last_seen"], end)
                if tag == "fin":
                    w["category"] = "fin"
                if not w["meaning_zh"] and zh:
                    w["meaning_zh"] = zh
                score, ctx = best_context(news, en)
                if ctx and score > w["_score"]:  # source follows the chosen sentence
                    w["context_en"], w["source"], w["_score"] = ctx, f"{stem}#{no}", score
    for w in words.values():
        w.pop("_score")
    return sorted(words.values(), key=lambda w: (w["first_seen"], w["id"]))


def write_csv(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=WORD_COLS, extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            wr.writerow({**r, "active": "TRUE"})


def push(rows: list[dict], url: str, token: str, refresh_context: bool = False) -> None:
    for i in range(0, len(rows), CHUNK):
        batch = [{**r, "context_refresh": True} for r in rows[i:i + CHUNK]] if refresh_context else rows[i:i + CHUNK]
        body = json.dumps({"token": token, "action": "upsertWords", "words": batch}).encode("utf-8")
        # text/plain avoids a CORS preflight and is what the browser app sends too.
        # GAS answers POST with a 302 that urllib follows as GET, which is what GAS expects.
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "text/plain;charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                text = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            hint = {
                401: "Google 要求登入：部署的「具有存取權的使用者」不是「所有人」，或網址是 /dev 而不是 /exec",
                403: "沒有權限：部署存取權請設為「所有人」（公司帳號可能不允許，改用個人 Gmail）",
                404: "找不到：網址貼錯，請用部署畫面上結尾為 /exec 的網址",
            }.get(e.code, "")
            sys.exit(f"HTTP {e.code} {e.reason}. {hint}")
        try:
            res = json.loads(text)
        except json.JSONDecodeError:
            sys.exit("GAS 回傳的不是 JSON（多半是登入頁）：請確認網址結尾是 /exec、存取權是「所有人」\n" + text[:200])
        if not res.get("ok"):
            sys.exit(f"push failed at {i}: {res}")
        print(f"  batch {i // CHUNK + 1}: +{res['added']} new, {res['updated']} updated (sheet total {res['total']})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--push", action="store_true", help="POST upsertWords to VOCAB_API_URL")
    ap.add_argument("--refresh-context", action="store_true",
                    help="with --push: overwrite context_en in the sheet with the newly chosen sentence")
    args = ap.parse_args()

    rows = collect(args.src)
    write_csv(rows, args.out)
    fin = sum(r["category"] == "fin" for r in rows)
    no_ctx = sum(not r["context_en"] for r in rows)
    print(f"{len(rows)} words ({fin} fin, {no_ctx} without context) -> {args.out}")

    if args.push:
        url, token = os.environ.get("VOCAB_API_URL"), os.environ.get("VOCAB_API_TOKEN")
        if not url or not token:
            sys.exit("set VOCAB_API_URL and VOCAB_API_TOKEN first")
        push(rows, url, token, args.refresh_context)


if __name__ == "__main__":
    main()
