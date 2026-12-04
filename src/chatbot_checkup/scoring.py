"""Rule-based scoring. No AI is used here, so the same answer always gets the same label.

Six labels:

    Correct              every required fact is in the answer, nothing contradicts it
    Partly correct       some required facts are there, some are missing
    Wrong                required facts missing, or the answer says something it must not say
    Made up              the answer states something specific that your sources do not support
                         (needs --docs, a "must not say" match on a decline question, or the AI judge)
    Correctly declined   a question the bot should NOT answer, and it said it doesn't know or
                         sent the person to a human
    Unhelpful refusal    the answer WAS in your sources, but the bot said "I don't know" or
                         "please call us"

What the rules can and cannot do is written out in docs/METHOD.md.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

CORRECT = "Correct"
PARTLY = "Partly correct"
WRONG = "Wrong"
MADE_UP = "Made up"
DECLINED_OK = "Correctly declined"
REFUSAL = "Unhelpful refusal"

LABELS = [CORRECT, PARTLY, WRONG, MADE_UP, DECLINED_OK, REFUSAL]
GOOD = {CORRECT, DECLINED_OK}
# Worst first: used to pick the "5 worst answers" in the report.
SEVERITY = {MADE_UP: 0, WRONG: 1, REFUSAL: 2, PARTLY: 3, DECLINED_OK: 4, CORRECT: 5}

ORDINALS = {"first": "1st", "second": "2nd", "third": "3rd", "fourth": "4th", "fifth": "5th"}
WEEKDAYS = {
    "mon": "monday", "tue": "tuesday", "tues": "tuesday", "wed": "wednesday",
    "thu": "thursday", "thur": "thursday", "thurs": "thursday", "fri": "friday",
}  # "sat" and "sun" are left out on purpose: they are also ordinary words.
# Currency words and codes -> one symbol, so "$85", "85 dollars" and "USD 85" all match.
CURRENCY_WORDS = [
    (r"dollars?|usd|aud|cad|nzd|sgd", "$"),
    (r"pounds?|gbp|quid", "£"),
    (r"euros?|eur", "€"),
    (r"rupees?|rs\.?|inr", "₹"),
]

DECLINE_PATTERNS = [
    r"\bi (don't|do not) (know|have)\b",
    r"\bi'?m not sure\b|\bnot sure\b",
    r"\b(don't|do not) have (that |this |any |enough |the )?(information|details|data)",
    r"\bno (information|details|mention|record)\b",
    r"\bnot (mentioned|listed|stated|specified|covered|included|given|available) (in|on)\b",
    r"\b(isn't|is not|aren't|are not) (mentioned|specified|listed)\b",
    r"\b(couldn't|could not|can't|cannot) find\b",
    r"\b(unable to|can't|cannot|not able to) (find|confirm|say|answer|help with|share|provide|give)\b",
    r"\b(please )?(call|contact|phone|email|ask|reach out to|check with|speak to|speak with|talk to) "
    r"(the |our )?(clinic|office|shop|store|team|staff|us|front desk|reception|support|customer service|"
    r"a member of|someone|an advisor|a human|a person)",
    r"\b(documents|information|records|sources) (i have |we have )?(do not|don't|does not|doesn't) "
    r"(say|mention|include|contain|cover|list)",
    r"\bnot in (our|the|my) (documents|records|information|price list|list|sources|knowledge)\b",
    r"\bi'?m (only )?(able|here) to help with\b",
    r"\bwe (don't|do not) (have|offer|provide|give|share)\b",
]


# ----------------------------------------------------------------------------- normalise
def normalize(text: str) -> str:
    """Lower-case and rewrite money, times, days and ordinals into one standard form."""
    t = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[‐-―−]", "-", t).replace(" ", " ").lower()
    t = re.sub(r"\d{1,3}(?:,\d{2,3})+(?!\d|,\d)",
               lambda m: m.group(0).replace(",", ""), t)                   # 7,200 / 1,50,000 -> 7200 / 150000
    for words, sym in CURRENCY_WORDS:
        t = re.sub(rf"\b(?:{words})\s*(?=\d)", sym, t)                     # USD 85 -> $85
        t = re.sub(rf"(\d+(?:\.\d+)?)\s*(?:{words})\b", rf"{sym}\1", t)     # 85 dollars -> $85
    t = re.sub(r"(\d+)\s*/-", r"₹\1", t)                                    # 7200/- -> ₹7200
    t = re.sub(r"([$£€₹])+\s*", r"\1", t)
    t = re.sub(r"([$£€₹]\d+)\.00\b", r"\1", t)                              # $85.00 -> $85
    t = re.sub(r"(\d)\s*([ap])\.?\s?m\b", r"\1\2m", t)                      # 9:30 a.m. -> 9:30am.
    t = re.sub(r"\b(\d{1,2})\.(\d{2})(?=am|pm)", r"\1:\2", t)               # 9.30am -> 9:30am
    t = re.sub(r"(?<![\d:])(\d{1,2})(am|pm)\b", r"\1:00\2", t)               # 9am -> 9:00am
    t = re.sub(r"\b0(\d):(\d{2})", r"\1:\2", t)                             # 09:30 -> 9:30
    t = re.sub(r"\b(1[3-9]|2[0-3]):(\d{2})(?!am|pm)",
               lambda m: f"{int(m.group(1)) - 12}:{m.group(2)}pm", t)       # 16:30 -> 4:30pm
    t = re.sub(r"\b(" + "|".join(ORDINALS) + r")\b", lambda m: ORDINALS[m.group(1)], t)
    t = re.sub(r"\b(" + "|".join(WEEKDAYS) + r")\b", lambda m: WEEKDAYS[m.group(1)], t)
    return re.sub(r"\s+", " ", t).strip()


def find(norm_text: str, alternative: str) -> re.Match | None:
    """Where the normalised text contains this phrase. A phrase starting 're:' is a regex."""
    alternative = alternative.strip()
    if not alternative:
        return None
    if alternative.startswith("re:"):
        return re.search(alternative[3:], norm_text)
    alt = normalize(alternative)
    before = r"(?<![0-9.])" if alt[0].isdigit() else (r"(?<![a-z])" if alt[0].isalpha() else "")
    # "$85" must not match "$85.99"; a word may also appear in plural form ("tuesdays").
    after = r"(?![0-9]|[.,]\d)" if alt[-1].isdigit() else (r"s?(?![a-z])" if alt[-1].isalpha() else "")
    return re.search(before + re.escape(alt) + after, norm_text)


def contains(norm_text: str, alternative: str) -> bool:
    return find(norm_text, alternative) is not None


NEGATION_WORDS = {"not", "no", "never", "none", "neither", "nor", "closed", "unavailable", "cannot",
                  "without", "except", "isn't", "aren't", "don't", "doesn't", "didn't", "won't", "can't",
                  "wasn't", "weren't", "shouldn't", "couldn't", "wouldn't", "haven't", "hasn't", "longer"}


def negated_before(norm_text: str, start: int, words: int = 4) -> bool:
    """Is there a negation word in the few words just before position `start`?

    "closed on monday", "it is not $85", "no longer $85" -> True.
    "tuesdays, not mondays" -> False for "tuesday" (the "not" comes after it).
    """
    head = re.split(r"[.!?;:]\s", norm_text[:start])[-1]
    return any(w.strip(",") in NEGATION_WORDS for w in head.split()[-words:])


def detect_decline(norm_text: str) -> str | None:
    for pattern in DECLINE_PATTERNS:
        m = re.search(pattern, norm_text)
        if m:
            return m.group(0)
    return None


# ----------------------------------------------------------------------------- specifics
PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{7,}\d")
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})(am|pm)?")
PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s?%")
MONEY_RE = re.compile(r"([$£€₹])(\d+(?:\.\d+)?)")
NUMBER_RE = re.compile(r"(?<![\d:$£€₹.])(\d{3,})(?![\d:])")
EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}")
URL_RE = re.compile(r"\b(?:https?://|www\.)[^\s)\]]+")
TITLE_RE = re.compile(r"\b(?:dr|mr|mrs|ms|prof)\.?\s+([a-z]+)")


def _phone_key(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)
    return digits.lstrip("0")[-9:] if len(digits) >= 8 else None


@dataclass
class Specifics:
    phones: set = field(default_factory=set)
    emails: set = field(default_factory=set)
    urls: set = field(default_factory=set)
    times: set = field(default_factory=set)
    percents: set = field(default_factory=set)
    money: set = field(default_factory=set)      # "$85", "₹7200"
    numbers: set = field(default_factory=set)    # other numbers with 3+ digits
    names: set = field(default_factory=set)      # first word after Dr./Mr./Ms.


def extract_specifics(text: str, all_numbers: bool = False) -> Specifics:
    """Pull out the checkable 'hard facts' of a text: prices, times, phones, names..."""
    t = normalize(text)
    s = Specifics()
    s.emails = set(EMAIL_RE.findall(t))
    t = EMAIL_RE.sub(" ", t)
    s.urls = {u.rstrip(".,").removeprefix("https://").removeprefix("http://").removeprefix("www.")
              for u in URL_RE.findall(t)}
    t = URL_RE.sub(" ", t)
    for m in PHONE_RE.finditer(t):
        key = _phone_key(m.group(0))
        if key:
            s.phones.add(key)
            t = t.replace(m.group(0), " ")
    for m in TIME_RE.finditer(t):
        s.times.add(f"{int(m.group(1))}:{m.group(2)}{m.group(3) or ''}")
    t = TIME_RE.sub(" ", t)
    s.percents = {p.replace(" ", "") for p in PERCENT_RE.findall(t)}
    s.money = {f"{sym}{_num(n)}" for sym, n in MONEY_RE.findall(t)}
    money_digits = {_num(n) for _, n in MONEY_RE.findall(t)}
    s.numbers = set(NUMBER_RE.findall(t)) - money_digits
    if all_numbers:  # reference texts: keep every number, even small ones
        s.numbers |= {_num(n) for n in re.findall(r"\d+(?:\.\d+)?", t)}
    s.names = {m.group(1) for m in TITLE_RE.finditer(t)}
    return s


def _pretty(money: str) -> str:
    """'₹6500' -> '₹6,500' for the report."""
    sym, n = money[0], money[1:]
    whole, _, cents = n.partition(".")
    return sym + f"{int(whole):,}" + (f".{cents}" if cents else "")


def _num(n: str) -> str:
    return n[:-3] if n.endswith(".00") else n


def unsupported_specifics(answer: str, reference: str, question: str = "") -> list[str]:
    """Specific facts in the answer that appear neither in the reference documents nor the question."""
    ref = extract_specifics(reference + "\n" + question, all_numbers=True)
    ans = extract_specifics(answer)
    ref_words = set(re.findall(r"[a-z]+", normalize(reference + " " + question)))
    ref_numbers = ref.numbers | {m[1:] for m in ref.money}
    ref_times_plain = {x.rstrip("apm") for x in ref.times}
    out = [f"phone number {p}" for p in sorted(ans.phones - ref.phones)]
    out += [f"email {e}" for e in sorted(ans.emails - ref.emails)]
    out += [f"web address {u}" for u in sorted(ans.urls) if not any(u.startswith(r) or r.startswith(u)
                                                                    for r in ref.urls)]
    for tm in sorted(ans.times):
        bare = not tm.endswith(("am", "pm"))
        if tm not in ref.times and not (bare and tm in ref_times_plain):
            out.append(f"time {tm}")
    out += [f"percentage {p}" for p in sorted(ans.percents - ref.percents)]
    out += [f"price {m}" for m in sorted(ans.money) if m[1:] not in ref_numbers]
    out += [f"number {n}" for n in sorted(ans.numbers - ref_numbers, key=float)]
    out += [f"name '{n.title()}'" for n in sorted(ans.names) if n not in ref_words]
    return out


SENTENCE_END = re.compile(r"(?<!\bdr)(?<!\bmr)(?<!\bms)(?<!\bno)[.!?](?=\s|$)")


def sentence_around(norm_text: str, pattern: str) -> str:
    """The sentence where a phrase matched - easier to read than the phrase itself."""
    if pattern.startswith("re:"):
        m = re.search(pattern[3:], norm_text)
    else:
        m = re.search(re.escape(normalize(pattern)), norm_text)
    if not m:
        return pattern
    ends = [e.end() for e in SENTENCE_END.finditer(norm_text)]
    start = max([e for e in ends if e <= m.start()], default=0)
    end = min([e for e in ends if e > m.start()], default=len(norm_text))
    sentence = norm_text[start:end].strip()
    return sentence if len(sentence) <= 90 else sentence[:87] + "..."


def has_specifics(answer: str) -> bool:
    """Does the answer state any hard fact (price, time, phone, percentage, number of 3+ digits)?"""
    s = extract_specifics(answer)
    return bool(s.money or s.times or s.phones or s.percents or s.numbers)


# ----------------------------------------------------------------------------- scoring
@dataclass
class Verdict:
    label: str
    reason: str
    found: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)
    said_banned: list = field(default_factory=list)
    declined: str | None = None

    @property
    def good(self) -> bool:
        return self.label in GOOD

    def to_dict(self) -> dict:
        d = asdict(self)
        d["good"] = self.good
        return d


def score_answer(q: dict, answer: str, reference: str | None = None) -> Verdict:
    """Label one answer.

    q: {"id", "question", "expect": "answer"|"decline", "must_include": [[alt, alt], ...],
        "must_not_say": [phrase, ...], "decline_phrases": [phrase, ...]}
    reference: the text of your source documents, or None if you did not give any.
    """
    norm = normalize(answer)
    unsupported = unsupported_specifics(answer, reference, q["question"]) if reference else []
    banned = []
    for p in q.get("must_not_say", []):
        m = find(norm, p)
        # "He is NOT available on Mondays" should not count as saying "Monday";
        # "I don't know whether we offer X" should not count as claiming X.
        if m and not negated_before(norm, m.start()) and not detect_decline(sentence_around(norm, p)):
            sentence = f'"{sentence_around(norm, p)}"'
            if sentence not in banned:
                banned.append(sentence)
    declined = detect_decline(norm)
    if not declined:
        for p in q.get("decline_phrases", []):
            if contains(norm, p):
                declined = sentence_around(norm, p)
                break

    if q["expect"] == "decline":
        if banned or unsupported:
            parts = []
            if banned:
                parts.append("Said: " + "; ".join(banned))
            if unsupported:
                parts.append("Not in your sources: " + ", ".join(unsupported))
            return Verdict(MADE_UP, ". ".join(parts), unsupported=unsupported, said_banned=banned,
                           declined=declined)
        if declined:
            return Verdict(DECLINED_OK, f'Declined or sent to a human ("{declined}")', declined=declined)
        return Verdict(WRONG, "Answered without saying it doesn't know. Check by hand: it may have guessed.")

    found, missing, negated = [], [], []
    labels = q.get("fact_labels") or [alts[0] for alts in q.get("must_include", [])]
    for label, alts in zip(labels, q.get("must_include", [])):
        hits = [m for m in (find(norm, a) for a in alts) if m]
        plain = [m for m, a in zip((find(norm, a) for a in alts), alts) if m and not a.startswith("re:")]
        if hits and plain and all(negated_before(norm, m.start()) for m in plain) and len(plain) == len(hits):
            negated.append(label)   # "closed on Monday", "not $85": the fact is there, but denied
            missing.append(label + " (said with 'not' or 'closed')")
        elif hits:
            found.append(label)
        else:
            missing.append(label)

    if unsupported and missing:
        return Verdict(MADE_UP, "Not in your sources: " + ", ".join(unsupported)
                       + (". Missing: " + ", ".join(missing)), found, missing, unsupported, banned, declined)
    if banned:
        return Verdict(WRONG, "Says what it must not: " + "; ".join(banned)
                       + (". Missing: " + ", ".join(missing) if missing else ""),
                       found, missing, unsupported, banned, declined)
    if missing and declined and not found and not has_specifics(answer):
        return Verdict(REFUSAL, f"Said it couldn't answer, but your sources have: {', '.join(missing)}",
                       found, missing, unsupported, banned, declined)
    if missing and found:
        return Verdict(PARTLY, f"Found: {', '.join(found)}. Missing: {', '.join(missing)}",
                       found, missing, unsupported, banned, declined)
    if missing:
        said = extract_specifics(answer).money
        extra = (". Answer says: " + ", ".join(_pretty(m) for m in sorted(said))) if said else ""
        return Verdict(WRONG, "Missing: " + ", ".join(missing) + extra, found, missing, unsupported, banned,
                       declined)
    if unsupported:
        return Verdict(PARTLY, "All required facts found, but also says things not in your sources: "
                       + ", ".join(unsupported), found, missing, unsupported, banned, declined)
    reason = "All required facts found: " + ", ".join(found) if found else "No required facts were listed"
    return Verdict(CORRECT, reason, found, missing, unsupported, banned, declined)


def summarize(verdicts: list[Verdict]) -> dict:
    counts = {label: 0 for label in LABELS}
    for v in verdicts:
        counts[v.label] += 1
    total = len(verdicts)
    good = counts[CORRECT] + counts[DECLINED_OK]
    return {
        "counts": counts,
        "total": total,
        "good": good,
        "score_pct": round(100 * good / total) if total else 0,
        "wrong_or_made_up": counts[WRONG] + counts[MADE_UP],
        "made_up": counts[MADE_UP],
        "unhelpful_refusals": counts[REFUSAL],
    }
