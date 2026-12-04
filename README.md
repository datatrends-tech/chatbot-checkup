# Chatbot Checkup

**Find out how often your chatbot gets it wrong, before your customers do.**

Chatbot Checkup asks your chatbot a list of questions, checks each answer against the facts you
gave it, and writes a one-page report anyone can read. It counts the two things that matter:

- **Wrong or made-up answers.** A wrong price, a policy that doesn't exist, a "yes" that should be a "no".
- **Unhelpful refusals.** "Sorry, I don't know, please call us" when the answer was in your documents.

Each answer gets one of six labels: **correct**, **partly correct**, **wrong**, **made up**,
**correctly declined** (it said it didn't know, and that was right) and **unhelpful refusal**.

It is free, open source (Apache 2.0), runs on your own computer, and needs no API key.

> **Just want a quick check, with no install?** Use the spreadsheet in
> [`templates/`](templates/): 10 questions, paste the answers, it scores itself.
> Works in Excel and Google Sheets.

## Try the demo (1 minute, no key, no cost)

You need Python 3.11 or newer ([python.org](https://www.python.org/downloads/); on Windows, tick
"Add python.exe to PATH").

```
python -m pip install git+https://github.com/datatrends-tech/chatbot-checkup
python -m chatbot_checkup demo --open
```

(This needs [git](https://git-scm.com/downloads) installed. `--open` opens the report in your browser.
Once installed, `chatbot-checkup` works as a shorter command on most computers.)

The demo scores answers recorded on 29 Nov 2026 from three chatbots (all built on Claude Haiku 5.5) answering
30 questions about **Sunrise Dental Clinic**, a fictional clinic: a plain chatbot with no documents, a quickly built document bot, and a properly
built one. Open `checkup-demo/demo-bot-C.html` to see the full report, including a before-and-after
comparison with Bot B.

| Bot | Scored correct, or rightly declined | Wrong or made up | Unhelpful refusals |
|---|---|---|---|
| A: plain chatbot, no documents | 40% | 2 | 16 |
| B: documents, built quickly | 90% | 2 | 0 |
| C: documents, built properly | 97% | 0 | 0 |

Bot A rarely lies, but on 16 of its 20 answerable questions it sends the customer to the phone. Bot B sounds
just as confident when it quotes last year's price.

## Check your own chatbot in 3 steps

**1. Write your questions** in a spreadsheet and save it as CSV (start from
[`examples/questions-example.csv`](examples/questions-example.csv)):

| id | question | expect | must_include | must_not_say | notes |
|---|---|---|---|---|---|
| P01 | How much is a standard cleaning? | answer | $85 \| 85 dollars | | |
| P02 | Which days is Dr. Lee in? | answer | Tuesday ; Thursday | re:monday\|wednesday\|friday | |
| P05 | Do you do teeth whitening at home? | decline | | re:^yes\b | Not offered |

- `expect`: `answer` if your documents answer it, `decline` if the bot should say it doesn't know.
- `must_include`: the facts a correct answer must contain. Separate facts with `;`, and different ways
  of writing one fact with `|`.
- `must_not_say`: phrases that make the answer wrong.

Read [How to write good test questions](docs/WRITING_QUESTIONS.md) first; it takes five minutes and
makes the result much more useful. Copy in the rows from the [10 trick questions](packs/trick-questions.csv) that suit
your business (each row's notes say when to keep or change it).

**2. Get your bot's answers.** Either by hand, for any chat window on any website:

```
chatbot-checkup sheet questions.csv --out answers.csv
```

Open `answers.csv`, ask the bot each question, paste each full answer into the `answer` column.

Or, if your bot has a web address (API), let the tool ask for you (see
[`examples/bot-settings.example.toml`](examples/bot-settings.example.toml)):

```
chatbot-checkup ask questions.csv --settings bot.toml --out answers.csv
```

**3. Make the report**:

```
chatbot-checkup score questions.csv answers.csv --docs my-documents/ --name "Our website bot" --open
```

`--docs` points at the documents your bot should answer from, saved as `.txt`, `.md`, `.csv` or
`.html`. With them, every price, time, phone number, email, web address, percentage and name in an
answer is checked against your documents, and anything that isn't there is flagged as possibly made up.

After you fix something, run it again with `--compare checkup-report.json` to get a before-and-after.

## Optional: an AI second opinion

Rules are predictable but literal. They can miss a made-up claim written in plain words. Add
`--judge` to also ask an AI model to label each answer. It uses **your** key and any service with an
OpenAI-style API (OpenAI, Google Gemini, Anthropic, Groq, or a local model with Ollama):

```
# Mac / Linux                                # Windows PowerShell
export CHECKUP_JUDGE_API_KEY="..."            $env:CHECKUP_JUDGE_API_KEY = "..."
export CHECKUP_JUDGE_BASE_URL="https://api.openai.com/v1"    # optional
export CHECKUP_JUDGE_MODEL="gpt-5-mini"                       # optional
chatbot-checkup score questions.csv answers.csv --docs my-documents/ --judge
```

The judge's labels are marked "suggested". Where the rules and the judge disagree, the answer goes on
a "please check by hand" list. **The judge sends each question, its expected facts, its "must not say" phrases and the
bot's answer to that AI company. Your documents and notes are not sent.** It asks before sending.

## What the score means, and what it doesn't

- It measures **your questions only**. Ten questions is a quick look; 50 or more from real customers
  is a measurement.
- It is not a certification, a guarantee or legal advice.
- How each label is decided, and the known limits of the rules, are written out in
  [docs/METHOD.md](docs/METHOD.md).

## Privacy and safety

- Nothing leaves your computer unless you run `ask` (it sends your questions to the bot you named) or
  `--judge` (see above).
- Keys are read from environment variables only, never from files in the folder, and never written to
  the report.
- **Only test chatbots you own or have permission to test.** `ask` waits 2 seconds between questions by
  default so it doesn't overload a live bot.

## When a score is not enough

If your bot answers customers about prices, policies, health, money or the law, an independent
check with a larger question set, root causes and a fix plan is worth it.
[DataTrends.tech runs AI Accuracy Checks](https://datatrends.tech/?utm_source=chatbot-checkup&utm_medium=readme).
Build chatbots for clients? Ask about referral and white-label checks.

## Licence

Apache License 2.0. Made by [DataTrends.tech](https://datatrends.tech/?utm_source=chatbot-checkup&utm_medium=readme).
Maintained as time allows; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
