"""Send each question to a chatbot's web address (API) and collect the answers.

Settings come from a small TOML file. Secrets never go in that file: write ${MY_KEY}
and the value is read from the environment variable MY_KEY on your computer.

    url = "https://example.com/api/chat"
    method = "POST"                          # optional, default POST
    pause_seconds = 2                        # optional, default 2 (be kind to live bots)
    timeout_seconds = 60                     # optional
    answer_path = "reply.text"               # where the answer sits in the JSON reply
    [headers]
    Authorization = "Bearer ${BOT_API_KEY}"
    [body]                                   # {question} is replaced by each question
    message = "{question}"
    session = "chatbot-checkup"
"""
from __future__ import annotations

import json
import os
import re
import time
import tomllib
import urllib.error
import urllib.request
from urllib.parse import urlparse
from pathlib import Path

from .files import InputError

ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _env(value: str) -> str:
    def repl(m: re.Match) -> str:
        name = m.group(1)
        if name not in os.environ:
            raise InputError(f"The settings file uses ${{{name}}}, but no environment variable "
                             f"called {name} is set on this computer.")
        return os.environ[name]
    return ENV_RE.sub(repl, value)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: a redirect could carry your key to another server."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"redirected to {newurl}; put that address in "
                                     "the settings instead", headers, fp)


def _fill(template, question: str):
    """Put the question into the body template (any depth), keeping JSON types."""
    if isinstance(template, str):
        return template.replace("{question}", question)
    if isinstance(template, dict):
        return {k: _fill(v, question) for k, v in template.items()}
    if isinstance(template, list):
        return [_fill(v, question) for v in template]
    return template


def dig(data, path: str):
    """Follow a path like 'choices.0.message.content' into parsed JSON."""
    cur = data
    for part in [p for p in path.split(".") if p]:
        if isinstance(cur, list) and part.lstrip("-").isdigit():
            cur = cur[int(part)]
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(part)
    return cur if isinstance(cur, str) else json.dumps(cur)


def load_settings(path: str | Path) -> dict:
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    if "url" not in cfg:
        raise InputError(f"{path} needs a url = \"...\" line.")
    if "answer_path" not in cfg:
        raise InputError(f"{path} needs answer_path, e.g. answer_path = \"reply\".")
    if not re.match(r"^https?://", cfg["url"]):
        raise InputError("url must start with https:// (or http:// for a bot on your own computer).")
    if ENV_RE.search(cfg["url"]) or ENV_RE.search(str(cfg.get("body", ""))):
        raise InputError("${...} values are only allowed under [headers], so a settings file can't send "
                         "your environment variables anywhere else.")
    if re.search(r"(key|token|secret)=", cfg["url"], re.I):
        raise InputError("Put keys under [headers] with ${MY_KEY}, not in the url.")
    return cfg


def ask_one(cfg: dict, question: str) -> str:
    url = cfg["url"]
    headers = {"Content-Type": "application/json", "User-Agent": "chatbot-checkup"}
    headers.update({k: _env(str(v)) for k, v in cfg.get("headers", {}).items()})
    body = json.dumps(_fill(cfg.get("body", {"question": "{question}"}), question)).encode()
    req = urllib.request.Request(url, data=body, headers=headers, method=cfg.get("method", "POST"))
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=cfg.get("timeout_seconds", 60)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return f"[ERROR: the bot replied with HTTP {e.code}]"
    except (urllib.error.URLError, TimeoutError) as e:
        return f"[ERROR: could not reach the bot: {getattr(e, 'reason', e)}]"
    try:
        return dig(json.loads(raw), cfg["answer_path"]).strip()
    except (json.JSONDecodeError, KeyError, IndexError):
        return f"[ERROR: could not find '{cfg['answer_path']}' in the reply: {raw[:200]}]"


def ask_all(cfg: dict, questions: list[dict], echo=print) -> dict[str, str]:
    names = sorted({n for v in cfg.get("headers", {}).values() for n in ENV_RE.findall(str(v))})
    if names:
        echo(f"Will send the value of {', '.join(names)} to {urlparse(cfg['url']).hostname}.")
    if cfg["url"].startswith("http://") and names and urlparse(cfg["url"]).hostname not in ("localhost", "127.0.0.1"):
        echo("Warning: this address is not https, so your key travels unencrypted.")
    pause = float(cfg.get("pause_seconds", 2))
    answers = {}
    for i, q in enumerate(questions):
        if i and pause > 0:
            time.sleep(pause)
        answers[q["id"]] = ask_one(cfg, q["question"])
        echo(f"  {q['id']}: {answers[q['id']][:70]!r}")
    return answers
