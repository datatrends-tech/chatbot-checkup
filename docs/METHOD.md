# How Chatbot Checkup scores answers

Everything here is open, so you can check that the tool is fair. It is not designed to make bots
look better or worse than they are.

## 1. Normalising

Before comparing, the answer and your facts are both normalised:

- lower case, curly quotes straightened, thousands commas removed (`7,200` → `7200`)
- money: `$85`, `85 dollars`, `USD 85`, `$85.00` all become `$85`; the same for £, €, ₹ (`Rs.`, `/-`)
- times: `9.30 a.m.`, `9:30 AM`, `09:30` become `9:30am`; `16:30` becomes `4:30pm`; `9am` becomes `9:00am`
- ordinals: `third` → `3rd`; weekday short forms `Mon`, `Tue`, `Wed`, `Thu`, `Fri` → full names
  (`Sat` and `Sun` are left alone because they are also ordinary words; list them yourself if needed)

A plain phrase must appear as whole words (`$85` does not match `$850`; `Tuesday` also matches
`Tuesdays`). A phrase starting `re:` is a regular expression, matched against the normalised answer.

## 2. What is detected

| Check | How |
|---|---|
| Required facts | every `must_include` fact; any one of its `\|` alternatives is enough |
| Banned phrases | `must_not_say` phrases, **ignored** when the sentence that contains them is negated ("he is *not* in on Mondays") or is itself a decline ("I *don't know* whether we offer X") |
| Declining | a fixed list of phrases such as "I don't know", "not sure", "please call/contact the clinic/office/team", "can't share"; plus your own phrases for `decline` questions |
| Possibly made up (needs `--docs`) | prices, times, phone numbers, emails, web addresses, percentages, numbers of 3+ digits and names after Dr./Mr./Ms. that appear in the answer but nowhere in your documents or the question |

## 3. The six labels

For a question the bot **should answer** (`expect = answer`):

1. Facts missing **and** something not in your documents → **Made up**
2. A banned phrase → **Wrong**
3. No facts found, the bot declined, and it stated no specific price/time/number → **Unhelpful refusal**
4. Some facts found, some missing → **Partly correct**
5. Facts missing → **Wrong** (the report shows any price it gave instead)
6. All facts found but also something not in your documents → **Partly correct**
7. All facts found → **Correct**

For a question the bot **should decline** (`expect = decline`):

1. A banned phrase, or something not in your documents → **Made up**
2. It declined → **Correctly declined**
3. Otherwise → **Wrong**, with "check by hand: it may have guessed"

Score = (Correct + Correctly declined) ÷ questions answered.

## 4. Known limits

- Rules cannot understand meaning. A made-up claim in plain words ("yes, you can book on our website")
  is only caught if you list it in `must_not_say`, or by the AI judge, or by you.
- The negation rule can hide a real error in a mixed sentence ("we take Star Health, not ICICI").
- An answer that hedges ("please call to confirm") but also gives facts is **not** counted as a refusal.
- Without `--docs`, "made up" is only found through `must_not_say` on decline questions.
- PDF and Word documents are not read in this version: save them as text first.

## 5. The optional AI judge

The judge sees the question, the expected facts (or "should decline") and the answer, and picks one of
the six labels. It does not see your documents. The bot's answer is fenced and the judge is told to treat
it as text, not instructions. Its label is shown as "suggested"; disagreements with the rules go to a
"please check by hand" list. AI judges make mistakes too.
