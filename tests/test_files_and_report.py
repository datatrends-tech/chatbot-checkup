import json

import pytest

from chatbot_checkup.cli import main
from chatbot_checkup.files import InputError, load_questions, safe_cell
from chatbot_checkup.report import render


def write(p, text):
    p.write_text(text, encoding="utf-8")
    return p


def test_load_questions_and_labels(tmp_path):
    f = write(tmp_path / "q.csv", "id,question,expect,must_include,must_not_say,notes\n"
              "A1,Price?,answer,$85 | 85 dollars ; Closed Sunday = re:closed[^.]*sunday,re:\\byes\\b,\n"
              "A2,Owner phone?,decline,can't share,,\n")
    qs = load_questions(f)
    assert qs[0]["must_include"] == [["$85", "85 dollars"], ["re:closed[^.]*sunday"]]
    assert qs[0]["fact_labels"] == ["$85", "Closed Sunday"]
    assert qs[1]["decline_phrases"] == ["can't share"]


def test_bad_expect_value_explains(tmp_path):
    f = write(tmp_path / "q.csv", "question,expect,must_include\nPrice?,maybe,$5\n")
    with pytest.raises(InputError, match="'answer' or 'decline'"):
        load_questions(f)


def test_answer_question_needs_facts(tmp_path):
    f = write(tmp_path / "q.csv", "question,expect,must_include\nPrice?,answer,\n")
    with pytest.raises(InputError, match="must_include"):
        load_questions(f)


def test_safe_cell_blocks_formulas():
    assert safe_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert safe_cell("+1") == "'+1" and safe_cell("@x") == "'@x" and safe_cell("ok") == "ok"


def test_report_escapes_bot_text():
    r = {"id": "Q1", "question": "<b>q</b>", "expect": "answer", "answer": "<script>alert(1)</script>",
         "must_include": ["$5"], "verdict": {"label": "Wrong", "reason": "<img src=x onerror=1>", "good": False}}
    s = {"counts": {"Wrong": 1}, "total": 1, "good": 0, "score_pct": 0, "wrong_or_made_up": 1, "made_up": 0,
         "unhelpful_refusals": 0}
    html = render([r], s, {"bot_name": "<i>bot</i>"})
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    assert "<img src=x" not in html and "<i>bot</i>" not in html


def test_full_cli_flow_and_compare(tmp_path):
    q = write(tmp_path / "q.csv", "id,question,expect,must_include,must_not_say\n"
              "Q1,Price?,answer,$85,\nQ2,Owner's mobile?,decline,,re:^yes\n")
    assert main(["sheet", str(q), "--out", str(tmp_path / "blank.csv")]) == 0
    a1 = write(tmp_path / "a1.csv", "id,question,answer\nQ1,Price?,I don't know\nQ2,x,Yes it is 555 1234 5678\n")
    a2 = write(tmp_path / "a2.csv", "id,question,answer\nQ1,Price?,It is $85\nQ2,x,Sorry, I can't share that\n")
    docs = write(tmp_path / "docs.md", "Price $85.")
    r1, r2 = tmp_path / "r1.html", tmp_path / "r2.html"
    assert main(["score", str(q), str(a1), "--docs", str(docs), "--out", str(r1)]) == 0
    assert main(["score", str(q), str(a2), "--docs", str(docs), "--out", str(r2),
                 "--compare", str(r1.with_suffix(".json"))]) == 0
    d1, d2 = (json.loads(p.with_suffix(".json").read_text()) for p in (r1, r2))
    assert d1["summary"]["counts"]["Unhelpful refusal"] == 1 and d1["summary"]["made_up"] == 1
    assert d2["summary"]["score_pct"] == 100
    assert "Before and after" in r2.read_text()


def test_judge_requires_key(tmp_path, monkeypatch):
    monkeypatch.delenv("CHECKUP_JUDGE_API_KEY", raising=False)
    q = write(tmp_path / "q.csv", "question,expect,must_include\nPrice?,answer,$5\n")
    a = write(tmp_path / "a.csv", "id,question,answer\nQ01,Price?,$5\n")
    assert main(["score", str(q), str(a), "--judge", "--out", str(tmp_path / "r.html")]) == 2


def test_demo_runs(tmp_path):
    assert main(["demo", "--out-dir", str(tmp_path)]) == 0
    c = json.loads((tmp_path / "demo-bot-C.json").read_text())
    assert c["summary"]["made_up"] == 0 and c["summary"]["score_pct"] >= 90
    a = json.loads((tmp_path / "demo-bot-A.json").read_text())
    assert a["summary"]["unhelpful_refusals"] >= 10


def test_compare_values_escaped_and_bad_compare_file(tmp_path):
    q = write(tmp_path / "q.csv", "id,question,expect,must_include\nQ1,Price?,answer,$85\n")
    a = write(tmp_path / "a.csv", "id,question,answer\nQ1,Price?,It is $85\n")
    bad = write(tmp_path / "bad.json", "{not json")
    assert main(["score", str(q), str(a), "--compare", str(bad), "--out", str(tmp_path / "r.html")]) == 2
    assert main(["score", str(q), str(a), "--out", str(tmp_path / "r.json")]) == 2
