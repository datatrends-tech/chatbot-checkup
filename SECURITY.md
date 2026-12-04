# Security

Please report a security problem privately with the **Report a vulnerability** button on this repository's Security tab, not in a public issue.
We aim to reply within 7 days.

How the tool handles secrets and data:

- API keys are read only from environment variables on your computer (`${MY_KEY}`, allowed only under `[headers]` in a settings file). They are never written to reports, results or logs. Redirects are never followed, so a key can't be carried to another server.
- Nothing leaves your computer unless you run `ask` (it sends your questions to the bot you named) or `score --judge` (it sends each question, its expected facts, its "must not say" phrases and the bot's answer to the AI company you set up). Your source documents are never sent anywhere.
- Bot answers are treated as untrusted text: they are escaped in the HTML report, and cells that start with `=`, `+`, `-` or `@` are neutralised in CSV exports so a spreadsheet won't run them as formulas.
