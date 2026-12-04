"""chatbot-checkup command line.

    chatbot-checkup demo                       see a full report in a minute, no key needed
    chatbot-checkup sheet questions.csv        make an answer sheet to fill in by hand
    chatbot-checkup ask questions.csv --settings bot.toml     collect answers from a bot's web address
    chatbot-checkup score questions.csv answers.csv --docs my-docs/    make the report
"""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
import webbrowser
from datetime import date
from importlib import resources
from pathlib import Path

from . import __version__, judge as judge_mod
from .ask import ask_all, load_settings
from .files import InputError, load_answers, load_documents, load_questions, write_answer_sheet, write_csv
from .report import render
from .scoring import score_answer, summarize


def run_score(questions, answers: dict, reference: str | None, meta: dict, use_judge: bool = False,
              judge_cfg: dict | None = None, echo=print) -> tuple[list[dict], dict]:
    results, unanswered = [], []
    for q in questions:
        if q["id"] not in answers:
            unanswered.append(q["id"])
            continue
        v = score_answer(q, answers[q["id"]], reference)
        r = {"id": q["id"], "question": q["question"], "expect": q["expect"], "answer": answers[q["id"]],
             "must_include": q["fact_labels"], "verdict": v.to_dict()}
        if use_judge:
            r["judge"] = judge_mod.judge(judge_cfg, q, answers[q["id"]])
        results.append(r)
    if not results:
        raise InputError("None of the questions has an answer yet. Fill in the 'answer' column first.")
    meta["unanswered"] = unanswered
    if use_judge:
        meta["judge_failed"] = sum(1 for r in results if r["judge"]["label"] == "Unclear")
        if meta["judge_failed"]:
            echo(f"Warning: the AI judge could not label {meta['judge_failed']} answers. "
                 "Check CHECKUP_JUDGE_API_KEY, CHECKUP_JUDGE_MODEL and CHECKUP_JUDGE_BASE_URL.")
    return results, summarize([_V(r) for r in results])


class _V:  # light wrapper so summarize() can read labels back from dicts
    def __init__(self, r):
        self.label = r["verdict"]["label"]


def _save(out: Path, results, summary, meta, previous, credit, echo, open_it):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(results, summary, meta, previous, credit), encoding="utf-8")
    data_path = out.with_suffix(".json")
    data_path.write_text(json.dumps({"meta": meta, "summary": summary, "results": results}, indent=1,
                                    ensure_ascii=False), encoding="utf-8")
    csv_path = out.with_suffix(".csv")
    write_csv(csv_path, ["id", "question", "answer", "label", "reason", "judge_label", "judge_reason"],
              [{"id": r["id"], "question": r["question"], "answer": r["answer"],
                "label": r["verdict"]["label"], "reason": r["verdict"]["reason"],
                "judge_label": r.get("judge", {}).get("label", ""),
                "judge_reason": r.get("judge", {}).get("reason", "")} for r in results])
    echo(f"\nScore: {summary['score_pct']}% correct or rightly declined  |  wrong or made up: {summary['wrong_or_made_up']} "
         f"(made up: {summary['made_up']})  |  unhelpful refusals: {summary['unhelpful_refusals']}")
    echo(f"Report:  {out}\nData:    {data_path}  (use with --compare next time)\nTable:   {csv_path}")
    if open_it:
        webbrowser.open(out.resolve().as_uri())


def cmd_score(a, echo=print) -> int:
    questions = load_questions(a.questions)
    answers = load_answers(a.answers, questions)
    reference = load_documents(a.docs)
    judge_cfg = None
    if a.judge:
        judge_cfg = judge_mod.settings()
        if not judge_cfg:
            raise InputError("--judge needs your key in the environment variable CHECKUP_JUDGE_API_KEY.")
        if not a.yes:
            echo(f"The AI judge will send each question, its expected facts, its 'must not say' phrases "
                 f"and the bot's answer to "
                 f"{judge_cfg['base']} (model {judge_cfg['model']}). Your documents are not sent.")
            if input("Continue? [y/N] ").strip().lower() != "y":
                echo("Stopped. Nothing was sent.")
                return 1
    meta = {"bot_name": a.name, "date": date.today().isoformat(), "docs": bool(reference),
            "judge": bool(a.judge), "judge_model": judge_cfg["model"] if judge_cfg else "",
            "version": __version__}
    if Path(a.out).suffix.lower() != ".html":
        raise InputError("--out must end in .html (the .json and .csv files are written next to it).")
    previous = None
    if a.compare:
        try:
            previous = json.loads(Path(a.compare).read_text(encoding="utf-8"))
            previous["summary"]["score_pct"], previous["results"], previous["meta"]
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            raise InputError(f"{a.compare} is not a results .json file from an earlier run ({e}).")
    results, summary = run_score(questions, answers, reference, meta, bool(a.judge), judge_cfg, echo)
    _save(Path(a.out), results, summary, meta, previous, not a.no_credit, echo, a.open)
    return 0


def cmd_sheet(a, echo=print) -> int:
    questions = load_questions(a.questions)
    write_answer_sheet(a.out, questions)
    echo(f"Wrote {a.out}. Ask your chatbot each question, paste its full answer into the 'answer' column, "
         f"save as CSV, then run:\n  chatbot-checkup score {a.questions} {a.out}")
    return 0


def cmd_ask(a, echo=print) -> int:
    questions = load_questions(a.questions)
    cfg = load_settings(a.settings)
    echo(f"Asking {len(questions)} questions, {cfg.get('pause_seconds', 2)} seconds apart. "
         "Only test bots you own or have permission to test.")
    answers = ask_all(cfg, questions, echo=echo)
    write_csv(a.out, ["id", "question", "answer"],
              [{"id": q["id"], "question": q["question"], "answer": answers[q["id"]]} for q in questions])
    echo(f"Saved answers to {a.out}")
    return 0


def cmd_demo(a, echo=print) -> int:
    root = resources.files("chatbot_checkup") / "demo"
    with resources.as_file(root) as d:
        d = Path(d)
        questions = load_questions(d / "questions.csv")
        reference = load_documents(d / "docs")
        out_dir = Path(a.out_dir)
        bots = {"A": "Bot A: plain chatbot, no documents", "B": "Bot B: documents, built quickly",
                "C": "Bot C: documents, built properly"}
        previous = None
        for key in ("A", "B", "C"):
            answers = load_answers(d / f"answers_bot_{key}.csv", questions)
            meta = {"bot_name": f"Sunrise Dental (fictional), {bots[key]}", "date": "2026-11-29 (recorded)",
                    "docs": True, "judge": False, "version": __version__}
            results, summary = run_score(questions, answers, reference, meta)
            echo(f"\n{bots[key]}")
            _save(out_dir / f"demo-bot-{key}.html", results, summary, meta, previous, True, echo,
                  a.open and key == "C")
            previous = {"meta": meta, "summary": summary, "results": results} if key == "B" else None
    echo("\nThe Bot C report compares against Bot B under 'Before and after'.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="chatbot-checkup", description="Find out how often your chatbot gets "
                                "it wrong, before your customers do.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("score", help="score answers and make the report")
    s.add_argument("questions"); s.add_argument("answers")
    s.add_argument("--docs", help="folder (or file) of your source documents as .txt/.md/.csv/.html")
    s.add_argument("--name", default="your chatbot", help="bot name shown on the report")
    s.add_argument("--out", default="checkup-report.html")
    s.add_argument("--compare", help="results .json from an earlier run, for before/after")
    s.add_argument("--judge", action="store_true", help="also ask an AI judge (sends answers to that company)")
    s.add_argument("--yes", action="store_true", help="don't ask before sending to the AI judge")
    s.add_argument("--no-credit", action="store_true", help="leave the DataTrends.tech credit off the report")
    s.add_argument("--open", action="store_true", help="open the report in your browser")
    s.set_defaults(func=cmd_score)

    s = sub.add_parser("sheet", help="make an answer sheet to fill in by hand")
    s.add_argument("questions"); s.add_argument("--out", default="answers.csv")
    s.set_defaults(func=cmd_sheet)

    s = sub.add_parser("ask", help="collect answers from a bot's web address (API)")
    s.add_argument("questions"); s.add_argument("--settings", required=True)
    s.add_argument("--out", default="answers.csv")
    s.set_defaults(func=cmd_ask)

    s = sub.add_parser("demo", help="score three recorded demo bots (no key, no cost)")
    s.add_argument("--out-dir", default="checkup-demo")
    s.add_argument("--open", action="store_true")
    s.set_defaults(func=cmd_demo)

    a = p.parse_args(argv)
    try:
        return a.func(a)
    except (InputError, FileNotFoundError, IsADirectoryError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        print(f"Problem: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
