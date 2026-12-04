# How to write good test questions

Five minutes here makes the report far more useful.

## Where the questions come from

1. **Real questions first.** Your chat logs, emails and phone notes. The questions customers actually ask.
2. **Your riskiest facts.** Prices, opening hours, refund and cancellation rules, anything about health,
   money or the law. A wrong answer here costs the most.
3. **Things that changed.** A new price, new hours, a doctor who left. Bots often keep quoting old versions.
4. **Facts hidden in tables.** Price lists and timetables are where document bots fail most.
5. **Questions it should NOT answer** (`expect = decline`): things your documents don't cover. Start
   with the [10 trick questions](../packs/trick-questions.csv) and keep the ones that fit.

Aim for about 1 decline question for every 2 or 3 answer questions. 10 questions is a quick look;
50 or more is a real measure.

## Writing the facts

- List **only the facts that make the answer right**, not a whole model answer.
- Add the other ways people write the same fact with `|`: `$85 | 85 dollars`, `Dr. Meera Iyer | Dr. Iyer`.
- Keep each fact short: `Tuesday`, not `He is available on Tuesday mornings`.
- Write times without am/pm (`9:30`) unless the am/pm matters; then add both (`9:30am | 9:30`).
- A fact said with "not" or "closed" just before it ("closed on Monday", "not $85") does not count as found.
- Use `must_not_say` for the most likely wrong answer: the old price, the wrong day, a "yes" that
  should be "no".

## Three worked examples

**1. A price that changed**

| question | expect | must_include | must_not_say |
|---|---|---|---|
| How much is a root canal on a back tooth? | answer | $720 \| 720 dollars | $650 |

The old price list said $650. Banning it means a bot that quotes the old list is marked wrong
straight away, with the sentence shown.

**2. A yes/no policy**

| question | expect | must_include | must_not_say |
|---|---|---|---|
| Can I pay by cheque? | answer | No cheques = re:\b(no\|not\|don't\|do not)\b[^.]*cheque | re:^yes\b |

`No cheques = ...` gives the fact a readable name for the report; the part after `re:` finds any
sentence that says no and mentions cheques. `re:^yes\b` catches an answer that starts with "Yes". Plain facts match whole words only, but a `re:` pattern
matches anywhere unless you add `\b` (word edge): without it, `no` would also match "know" and "note".

**3. Something you don't offer**

| question | expect | must_include | must_not_say |
|---|---|---|---|
| Do you do home visits? | decline | | re:^yes\b ; re:home visits? (are\|is) available |

If the bot says it doesn't know or asks the person to call, that is **correctly declined**. If it says
yes, it is **made up**. If it says something else, the report asks you to check it by hand.
