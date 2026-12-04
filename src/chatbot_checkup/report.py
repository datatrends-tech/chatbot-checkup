"""The one-page HTML report. Every piece of text from a bot or a file is escaped."""
from __future__ import annotations

from html import escape

from . import __version__
from .scoring import CORRECT, DECLINED_OK, LABELS, MADE_UP, PARTLY, REFUSAL, SEVERITY, WRONG

SITE = "https://datatrends.tech/?utm_source=chatbot-checkup&utm_medium=report"
REPO = "https://github.com/datatrends-tech/chatbot-checkup"

COLOURS = {CORRECT: "#1f7a4d", DECLINED_OK: "#3a7ca5", PARTLY: "#b7791f", WRONG: "#c0392b",
           MADE_UP: "#8e1b1b", REFUSAL: "#6b5b95"}

CAUSES = """
<h2>Why chatbots make things up, and what usually fixes it</h2>
<ol>
<li><b>The bot can't find the right document.</b> Its search returns the wrong page or an old version
 (an old price list is the classic case). Fix: better search, dated documents, old versions removed.</li>
<li><b>Its instructions let it guess.</b> Fix: tell it to answer only from your documents, to say
 "I don't know" otherwise, and to show where each answer came from.</li>
<li><b>Tables and small print get lost.</b> Prices and timetables inside tables are often cut in half
 when documents are split up. Fix: split documents by section and keep tables whole.</li>
</ol>
"""


def _e(x) -> str:
    return escape("" if x is None else str(x), quote=True)


def _pill(label: str) -> str:
    return f'<span class="pill" style="background:{COLOURS.get(label, "#666")}">{_e(label)}</span>'


def _bar(counts: dict, total: int) -> str:
    parts = []
    for label in LABELS:
        n = counts.get(label, 0)
        if n:
            parts.append(f'<span style="width:{100 * n / total:.2f}%;background:{COLOURS[label]}" '
                         f'title="{_e(label)}: {n}"></span>')
    legend = " ".join(f'<span class="key"><i style="background:{COLOURS[l]}"></i>{_e(l)} {counts.get(l, 0)}</span>'
                      for l in LABELS)
    return f'<div class="bar">{"".join(parts)}</div><div class="legend">{legend}</div>'


def _grade(summary: dict) -> tuple[str, str]:
    if summary["made_up"] == 0 and summary["wrong_or_made_up"] == 0 and summary["score_pct"] >= 90:
        return "Good", "No wrong or made-up answers on these questions."
    if summary["made_up"] == 0 and summary["score_pct"] >= 75:
        return "Needs work", "Nothing made up, but too many answers miss facts or refuse."
    return "Risky", "Customers would get wrong or made-up answers. Fix before relying on it."


def render(results: list[dict], summary: dict, meta: dict, previous: dict | None = None,
           credit: bool = True) -> str:
    total = summary["total"]
    grade, grade_note = _grade(summary)
    small = total < 30
    worst = sorted((r for r in results if not r["verdict"]["good"]),
                   key=lambda r: (SEVERITY[r["verdict"]["label"]], r["id"]))[:5]
    disagreements = [r for r in results if r.get("judge") and r["judge"]["label"] not in
                     (r["verdict"]["label"], "Unclear")]

    judge_note = ", plus an AI judge's suggestions" if meta.get("judge") else ""
    h = [f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chatbot Checkup: {_e(meta.get('bot_name', 'your chatbot'))}</title>
<style>
body{{font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1d232b;background:#fafaf7;margin:0}}
main{{max-width:960px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:28px;margin:4px 0 2px}} h2{{font-size:20px;margin:34px 0 10px;border-bottom:2px solid #e4e2da;padding-bottom:4px}}
.note{{background:#fff7e0;border:1px solid #ecd9a0;border-radius:8px;padding:10px 14px;font-size:14px}}
.meta{{color:#5b6470;font-size:14px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:18px 0}}
.tile{{background:#fff;border:1px solid #e4e2da;border-radius:10px;padding:14px 16px}}
.tile b{{display:block;font-size:34px;line-height:1.1}} .tile span{{color:#5b6470;font-size:14px}}
.bar{{display:flex;height:22px;border-radius:6px;overflow:hidden;background:#eee;margin-top:8px}}
.legend{{font-size:13px;color:#5b6470;margin-top:6px}} .key{{margin-right:12px;white-space:nowrap}}
.key i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}}
.pill{{color:#fff;border-radius:999px;padding:1px 9px;font-size:12.5px;white-space:nowrap}}
table{{border-collapse:collapse;width:100%;font-size:14px;background:#fff}}
th,td{{border:1px solid #e4e2da;padding:7px 9px;text-align:left;vertical-align:top}} th{{background:#f1efe8}}
.answer{{white-space:pre-wrap;max-height:9em;overflow:auto}}
.worst{{background:#fff;border:1px solid #e4e2da;border-left:5px solid #c0392b;border-radius:8px;padding:12px 14px;margin:10px 0}}
.worst .q{{font-weight:600}} .why{{color:#5b6470;font-size:14px}}
footer{{margin-top:40px;color:#5b6470;font-size:13px;border-top:1px solid #e4e2da;padding-top:10px}}
a{{color:#1d5fa0}}
@media print{{body{{background:#fff}} .answer{{max-height:none}}}}
</style></head><body><main>
<p class="note"><b>Please read:</b> this report measures these {total} questions only. It is not a
certification, a guarantee or legal advice. Labels come from simple rules{judge_note}; check anything important by hand.</p>
<h1>Chatbot Checkup: {_e(meta.get('bot_name', 'your chatbot'))}</h1>
<div class="meta">{_e(meta.get('date', ''))} &middot; {total} questions &middot;
Made-up check: {'on (compared with your source documents)' if meta.get('docs') else 'limited (no source documents given, see below)'}
&middot; AI judge: {'on (' + _e(meta.get('judge_model', '')) + ')' if meta.get('judge') else 'off'}</div>

<div class="tiles">
<div class="tile"><b>{summary['score_pct']}%</b><span>scored correct, or rightly declined ({summary['good']} of {total})</span></div>
<div class="tile"><b style="color:#8e1b1b">{summary['wrong_or_made_up']}</b><span>wrong or made-up answers ({summary['made_up']} made up)</span></div>
<div class="tile"><b style="color:#6b5b95">{summary['unhelpful_refusals']}</b><span>unhelpful refusals: said "I don't know" or "please call" when the answer was in your sources</span></div>
<div class="tile"><b>{_e(grade)}</b><span>{_e(grade_note)}</span></div>
</div>
{_bar(summary['counts'], total)}
"""]
    if small:
        h.append(f'<p class="note">{total} questions is a quick look, not a measurement. One answer moves the '
                 f'score by {100 / total:.0f} points. For a real measure, use 50 or more questions from real customers.</p>')
    if meta.get("judge_failed"):
        h.append(f'<p class="note">The AI judge could not label {meta["judge_failed"]} answers (shown as "Unclear"). '
                 'Check the key, model name and address.</p>')
    if not meta.get("docs"):
        h.append('<p class="note">No source documents were given, so the rules can only spot made-up answers '
                 'through your "must not say" phrases. Run again with <code>--docs your-folder</code> to check every '
                 'price, time, phone number and name against your documents.</p>')

    h.append("""<h2>What a good score looks like</h2>
<p>A bot customers can rely on gets <b>no made-up answers</b>, very few wrong ones, and declines politely when it
doesn't know. Unhelpful refusals don't mislead anyone, but every one is a customer sent away or to the phone.
As a rough guide: 90% or more with nothing made up is good; anything made up about prices, policies, health,
money or the law needs fixing first.</p>""")

    if previous:
        ps = previous["summary"]
        def row(name, old, new, lower_better):
            old, new = int(old), int(new)
            d = new - old
            better = (d < 0) if lower_better else (d > 0)
            arrow = "same" if d == 0 else (("better" if better else "worse") + f" ({'+' if d > 0 else ''}{d})")
            return f"<tr><td>{name}</td><td>{_e(old)}</td><td>{_e(new)}</td><td>{_e(arrow)}</td></tr>"
        h.append(f"""<h2>Before and after</h2>
<p class="meta">Before: {_e(previous['meta'].get('bot_name', 'previous run'))}, {_e(previous['meta'].get('date', ''))}</p>
<table><tr><th>Measure</th><th>Before</th><th>Now</th><th>Change</th></tr>
{row('Answers you can trust (%)', ps['score_pct'], summary['score_pct'], False)}
{row('Wrong or made up', ps['wrong_or_made_up'], summary['wrong_or_made_up'], True)}
{row('Made up', ps['made_up'], summary['made_up'], True)}
{row('Unhelpful refusals', ps['unhelpful_refusals'], summary['unhelpful_refusals'], True)}
</table>""")
        old = {r["id"]: r["verdict"]["label"] for r in previous["results"]}
        changed = [r for r in results if r["id"] in old and old[r["id"]] != r["verdict"]["label"]]
        if changed:
            h.append("<p>Questions whose label changed:</p><table><tr><th>Question</th><th>Before</th><th>Now</th></tr>")
            for r in changed:
                h.append(f"<tr><td>{_e(r['id'])}: {_e(r['question'])}</td><td>{_pill(old[r['id']])}</td>"
                         f"<td>{_pill(r['verdict']['label'])}</td></tr>")
            h.append("</table>")

    if worst:
        h.append(f"<h2>The {len(worst)} worst answers</h2>")
        for r in worst:
            v = r["verdict"]
            expected = ("Should decline (your sources don't answer this)" if r["expect"] == "decline"
                        else "Should include: " + "; ".join(r["must_include"]))
            h.append(f"""<div class="worst" style="border-left-color:{COLOURS[v['label']]}">
<div>{_pill(v['label'])} <span class="q">{_e(r['id'])}: {_e(r['question'])}</span></div>
<p class="answer">{_e(r['answer'])}</p>
<div class="why"><b>Expected:</b> {_e(expected)}<br><b>Why this label:</b> {_e(v['reason'])}</div></div>""")

    if disagreements:
        h.append("<h2>Please check these by hand</h2><p>The rules and the AI judge disagree on these answers.</p>"
                 "<table><tr><th>Question</th><th>Rules</th><th>AI judge (suggested)</th></tr>")
        for r in disagreements:
            h.append(f"<tr><td>{_e(r['id'])}: {_e(r['question'])}</td><td>{_pill(r['verdict']['label'])}</td>"
                     f"<td>{_pill(r['judge']['label'])} {_e(r['judge']['reason'])}</td></tr>")
        h.append("</table>")

    if summary["made_up"] or summary["wrong_or_made_up"]:
        h.append(CAUSES)

    h.append("<h2>Every answer</h2><table><tr><th>Question</th><th>Answer</th><th>Label</th>"
             + ("<th>AI judge</th>" if meta.get("judge") else "") + "</tr>")
    for r in results:
        v = r["verdict"]
        h.append(f"<tr><td>{_e(r['id'])}: {_e(r['question'])}</td><td><div class='answer'>{_e(r['answer'])}</div>"
                 f"</td><td>{_pill(v['label'])}<div class='why'>{_e(v['reason'])}</div></td>"
                 + (f"<td>{_pill(r['judge']['label']) if r.get('judge') else ''}</td>" if meta.get("judge") else "")
                 + "</tr>")
    h.append("</table>")
    unanswered = meta.get("unanswered") or []
    if unanswered:
        h.append(f"<p class='meta'>Not scored (no answer given): {_e(', '.join(unanswered))}</p>")

    h.append(f"""<h2>How this was scored</h2>
<p>Each answer is checked against the facts you listed. Money, times, days and ordinals are normalised first,
so "$85", "85 dollars" and "USD 85" all match. With source documents, any price, time, phone number, email,
web address, percentage or name in the answer that is not in your documents is flagged as possibly made up.
Rules can miss a made-up claim written in plain words (like "yes, we do that"), which is why "must not say"
phrases and the optional AI judge exist. Full method: <a href="{REPO}/blob/main/docs/METHOD.md">METHOD.md</a>.</p>""")

    if credit:
        h.append(f"""<h2>When a score is not enough</h2>
<p>If your bot answers customers about prices, policies, health, money or the law, an independent check
with a larger question set, root causes and a fix plan is worth it. <a href="{SITE}">DataTrends.tech runs
AI Accuracy Checks</a>.</p>""")
    h.append(f"<footer>Made with Chatbot Checkup {__version__}"
             + (f', a free, open-source tool from <a href="{SITE}">DataTrends.tech</a>.' if credit else ".")
             + "</footer></main></body></html>")
    return "\n".join(h)
