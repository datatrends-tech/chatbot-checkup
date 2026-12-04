"""Reading questions, answers and source documents; writing results safely."""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

QUESTION_COLUMNS = ["id", "question", "expect", "must_include", "must_not_say", "notes"]
ANSWER_COLUMNS = ["id", "question", "answer"]
DOC_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".html", ".htm"}


class InputError(ValueError):
    """A problem in a file the user wrote. The message says how to fix it."""


def _read_csv(path: Path) -> list[dict]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="cp1252")  # Excel on Windows sometimes saves this way
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        extra = r.pop(None, None)  # an unquoted comma split the last cell: glue it back
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        if extra:
            last = list(row)[-1]
            row[last] = ",".join([row[last]] + [e for e in extra if e is not None]).strip()
        out.append(row)
    return out


def _split(cell: str) -> list[str]:
    return [p.strip() for p in cell.split(";") if p.strip()]


def _alternatives(cell_part: str) -> tuple[str, list[str]]:
    """'$85 | 85 dollars' -> label '$85', two alternatives.

    'Closed on 2nd Sunday = re:closed[^.]*2nd' -> a readable label for a regex.
    A part starting 're:' is one regex, '|' and all.
    """
    label = None
    m = re.match(r"^([^=|]+?)\s+=\s+(.+)$", cell_part)
    if m:
        label, cell_part = m.group(1).strip(), m.group(2).strip()
    if cell_part.startswith("re:"):
        return label or "(pattern) " + cell_part[3:40], [cell_part]
    alts = [a.strip() for a in cell_part.split("|") if a.strip()]
    return label or alts[0], alts


def load_questions(path: str | Path) -> list[dict]:
    """Questions CSV.

    expect        'answer' (the bot should answer) or 'decline' (it should say it doesn't know)
    must_include  facts separated by ';'. Alternatives for one fact separated by '|'.
                  e.g.  $85 | 85 dollars ; Tuesday
                  Optional readable name for a fact:  Closed on 2nd Sunday = re:closed[^.]*2nd
                  For a 'decline' question this column lists extra phrases that count as declining.
    must_not_say  phrases separated by ';' that make the answer wrong (or made up, for 'decline').
    A phrase starting 're:' is a regular expression, matched against the normalised answer.
    """
    path = Path(path)
    rows = _read_csv(path)
    if not rows:
        raise InputError(f"{path} has no questions.")
    missing_cols = {"question", "expect"} - set(rows[0])
    if missing_cols:
        raise InputError(f"{path} needs the columns: {', '.join(QUESTION_COLUMNS)}. "
                         f"Missing: {', '.join(sorted(missing_cols))}.")
    out, seen = [], set()
    for n, r in enumerate(rows, start=2):
        if not r.get("question"):
            continue
        qid = r.get("id") or f"Q{len(out) + 1:02d}"
        if qid in seen:
            raise InputError(f"{path} line {n}: the id '{qid}' is used twice.")
        seen.add(qid)
        expect = r.get("expect", "").lower()
        if expect not in ("answer", "decline"):
            raise InputError(f"{path} line {n}: 'expect' must be 'answer' or 'decline', not '{expect}'.")
        parsed = [_alternatives(g) for g in _split(r.get("must_include", ""))]
        groups = [alts for _, alts in parsed]
        q = {"id": qid, "question": r["question"], "expect": expect,
             "must_not_say": _split(r.get("must_not_say", "")), "notes": r.get("notes", "")}
        if expect == "answer":
            if not groups:
                raise InputError(f"{path} line {n} ({qid}): an 'answer' question needs at least one "
                                 "fact in must_include, or the tool cannot check it.")
            q["must_include"] = groups
            q["fact_labels"] = [label for label, _ in parsed]
        else:
            q["must_include"], q["fact_labels"] = [], []
            q["decline_phrases"] = [a for g in groups for a in g]
        out.append(q)
    return out


def load_answers(path: str | Path, questions: list[dict]) -> dict[str, str]:
    """Answers CSV with columns id, question, answer. Rows with an empty answer are skipped."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return {k: v for k, v in data.get("answers", data).items() if isinstance(v, str) and v.strip()}
    rows = _read_csv(path)
    by_question = {q["question"].strip().lower(): q["id"] for q in questions}
    answers = {}
    for r in rows:
        qid = r.get("id") or by_question.get(r.get("question", "").strip().lower())
        if qid and r.get("answer"):
            answers[qid] = r["answer"]
    return answers


def load_documents(folder: str | Path | None) -> str | None:
    """All text from the source documents your bot should answer from (txt, md, csv, html)."""
    if not folder:
        return None
    folder = Path(folder)
    files = [folder] if folder.is_file() else sorted(p for p in folder.rglob("*") if p.is_file())
    texts = [p.read_text(encoding="utf-8", errors="ignore") for p in files if p.suffix.lower() in DOC_SUFFIXES]
    if not texts:
        raise InputError(f"No .txt, .md, .csv or .html files found in {folder}. "
                         "Save your documents as text first (PDF and Word are not read in v1).")
    return "\n\n".join(texts)


def safe_cell(value) -> str:
    """Stop spreadsheet programs from running a cell as a formula (CSV injection)."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def write_csv(path: str | Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow([safe_cell(r.get(c, "")) for c in columns])


def write_answer_sheet(path: str | Path, questions: list[dict]) -> None:
    write_csv(path, ANSWER_COLUMNS, [{"id": q["id"], "question": q["question"], "answer": ""}
                                     for q in questions])
