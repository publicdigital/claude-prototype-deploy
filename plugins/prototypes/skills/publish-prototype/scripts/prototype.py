#!/usr/bin/env python3
"""Helper checks for the publish-prototype skill. Python standard library only.

  prototype.py password                       print a new random password
  prototype.py scan FOLDER                    look for things that must not be published
  prototype.py record [--from FILE] key=value ...  print the project's record as JSON
  prototype.py verify URL                     check that a signed-out visitor is stopped
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

MAX_DAYS = 100
MAX_FILE_BYTES = 2_000_000
SKIP_DIRS = {".git", ".netlify", "node_modules"}
# Leaves out characters that are easy to confuse when read aloud or copied by hand.
ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"

SECRETS = [
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("AWS access key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
    ("Anthropic or OpenAI key", r"\bsk-[A-Za-z0-9_-]{20,}"),
    ("Stripe key", r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}"),
    ("Slack token", r"\bxox[abeprs]-[A-Za-z0-9-]{10,}"),
    ("Google API key", r"\bAIza[A-Za-z0-9_-]{35}"),
    ("Netlify token", r"\bnfp_[A-Za-z0-9]{30,}"),
    ("password in a web address", r"\b[a-z][a-z0-9+]*://[^\s/:@'\"]+:[^\s/@'\"$]{4,}@"),
    ("hard-coded secret",
     r"(?i)(?:api[_-]?key|secret|passw(?:or)?d|token)"
     r"['\"]?\s*[:=]\s*['\"`][^'\"`\s$<{]{12,}['\"`]"),
    ("login token in a request", r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}"),
]
PERSONAL = [
    ("email address",
     r"\b[\w.+-]+@(?!(?:[\w-]+\.)*example\.)(?:[\w-]+\.)+[A-Za-z]{2,}\b"),
    ("National Insurance number", r"\b[A-CEGHJ-PR-TW-Z]{2} ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b"),
    ("UK phone number",
     r"(?<![\w.])(?:\+44[ -]?(?:\(0\)[ -]?)?|0)[1-9](?:[ -]?\d){8,9}(?!\w|\.\d)"),
]


def new_password() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(24))


def scan(folder: Path) -> tuple[list[str], list[str]]:
    """Return (blocking problems, things a person should look at).

    Never includes the matched text, so a secret isn't repeated in the chat.
    """
    problems, questions = [], []

    config = folder / "netlify.toml"
    publish = None
    if config.is_file():
        match = re.search(r"^\s*publish\s*=\s*[\"'](.+?)[\"']", config.read_text(), re.M)
        publish = match.group(1).strip("/") if match else None
    if publish in (None, "", "."):
        problems.append("netlify.toml must publish a subfolder, such as publish = \"site\"")

    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if SKIP_DIRS & set(relative.parts):
            continue
        if path.is_symlink():
            problems.append(f"{relative}: is a link to another file; replace it with a copy")
            continue
        if not path.is_file():
            continue
        if path.name.startswith(".env") and path.name != ".env.example":
            problems.append(f"{relative}: settings file that may hold secrets; remove it")
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            questions.append(f"{relative}: too large to check")
            continue
        data = path.read_bytes()
        if b"\0" in data:
            questions.append(f"{relative}: not a text file, so not checked")
            continue
        for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            for found, patterns in ((problems, SECRETS), (questions, PERSONAL)):
                for label, pattern in patterns:
                    if re.search(pattern, line):
                        found.append(f"{relative}:{number}: possible {label}")
    return problems, questions


REQUIRED = ("name", "client", "owner", "email", "created", "review_by")
EDITABLE = {"name", "client", "owner", "email", "review_by"}
OPTIONAL = ("checked", "result", "deploy", "repo")
RESULTS = ("passed", "needs-attention")


def build_record(previous: dict, changes: dict, today: date) -> dict:
    """Merge changes into a record and check it. The daily check reads this format."""
    unknown = set(changes) - EDITABLE - set(OPTIONAL)
    if unknown:
        raise ValueError(f"can't set: {', '.join(sorted(unknown))}")

    record = {"version": 1, "created": today.isoformat(), "extensions": 0, **previous, **changes}
    missing = [key for key in REQUIRED if not record.get(key)]
    if missing:
        raise ValueError(f"missing: {', '.join(missing)}")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", record["email"]):
        raise ValueError("email must be an email address")
    if record.get("result") and record["result"] not in RESULTS:
        raise ValueError(f"result must be one of: {', '.join(RESULTS)}")

    if previous.get("review_by") != record["review_by"]:
        review_by = date.fromisoformat(record["review_by"])
        latest = today + timedelta(days=MAX_DAYS)
        if not today < review_by <= latest:
            raise ValueError(f"review_by must be after today and no later than {latest}")
        if previous.get("review_by", "9999") < record["review_by"]:
            record["extensions"] = previous.get("extensions", 0) + 1
    return record


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def judge(status: int, location: str = "") -> tuple[int, str]:
    if status == 401:
        return 0, "PROTECTED: a signed-out visitor is stopped"
    if 300 <= status < 400 and "netlify.com" in location:
        return 1, "PRIVATE: visitors are asked for a Netlify login, not the password"
    if 200 <= status < 300:
        return 1, "OPEN: anyone with the address can see this site"
    return 2, f"UNCLEAR: the site answered {status}"


def verify(url: str) -> tuple[int, str]:
    if not url.startswith("https://"):
        return 2, "UNCLEAR: give the full https:// address"
    try:
        with urllib.request.build_opener(_NoRedirect).open(url, timeout=20) as response:
            return judge(response.status)
    except urllib.error.HTTPError as error:
        return judge(error.code, error.headers.get("Location", ""))
    except OSError as error:
        return 2, f"NOT CHECKED: couldn't reach the site from here ({error})"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("password")
    commands.add_parser("scan").add_argument("folder", type=Path)
    record = commands.add_parser("record")
    record.add_argument("--from", dest="previous", type=Path,
                        help="a file holding the current record")
    record.add_argument("changes", nargs="+", metavar="key=value")
    commands.add_parser("verify").add_argument("url")
    args = parser.parse_args()

    if args.command == "password":
        print(new_password())
    elif args.command == "scan":
        if not args.folder.is_dir():
            parser.error(f"{args.folder} is not a folder")
        problems, questions = scan(args.folder)
        for title, items in (("FIX BEFORE PUBLISHING", problems), ("LOOK AT THESE", questions)):
            if items:
                print(title, *(f"- {item}" for item in items), sep="\n")
        if not problems and not questions:
            print("Nothing found")
        return 1 if problems else 0
    elif args.command == "record":
        try:
            changes = dict(change.split("=", 1) for change in args.changes)
            previous = json.loads(args.previous.read_text()) if args.previous else {}
            print(json.dumps(build_record(previous, changes, date.today()), ensure_ascii=False))
        except (OSError, ValueError) as error:
            print(f"Record not valid: {error}", file=sys.stderr)
            return 1
    else:
        code, message = verify(args.url)
        print(message)
        return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
