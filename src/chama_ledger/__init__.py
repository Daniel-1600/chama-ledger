"""Command-line interface for reviewing a single chama export."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from openai import APIStatusError, OpenAIError
from pydantic import ValidationError

from .extract import Extraction, Message, Proposal, extract, read_messages
from .ledger import reconcile


def ask(m: Message, question: str) -> Proposal | None:
    print(f"\n#{m.id} {m.sender}: {m.text}\n{question}")
    print("Enter payment, pledge, request or repayment and amount (e.g. payment 750).")
    print("For approval or disbursement add borrower (e.g. approval 2000 Brian).")
    print(
        "Append #ID for a correction. Type ignore to dismiss or press Enter to defer."
    )
    while True:
        try:
            answer = input("> ").strip()
        except EOFError:
            return None
        if not answer:
            return None
        if answer == "ignore":
            return Proposal(
                id=m.id,
                kind="ignore",
                member=None,
                amount=None,
                replaces=None,
                question=None,
            )
        try:
            parts = answer.split()
            replaces = int(parts.pop()[1:]) if parts[-1].startswith("#") else None
            kind, amount, *borrower = parts
            if kind in ("review", "ignore") or bool(borrower) != (
                kind in ("approval", "disbursement")
            ):
                raise ValueError
            return Proposal(
                id=m.id,
                kind=kind,
                member=" ".join(borrower) or m.sender,
                amount=int(amount),
                replaces=replaces,
                question=None,
            )
        except ValueError:
            print("Use a listed action and whole shillings, or press Enter to defer.")


def display(report: dict):
    print(f"\n{report['status'].upper()} · KES · recorded totals reconciled")
    for title, columns in [
        ("Contributions", ["pledged", "paid", "pledge_due", "excess"]),
        ("Loans", ["requested", "approved", "disbursed", "repaid", "loan_due"]),
    ]:
        print(f"\n{title}")
        print(
            f"{'Member':<14}" + "".join(f"{k.replace('_', ' '):>12}" for k in columns)
        )
        for member, row in [*report["members"].items(), ("TOTAL", report["totals"])]:
            if title == "Loans" and not row["requested"] and member != "TOTAL":
                continue
            print(f"{member:<14}" + "".join(f"{row[k]:>12,}" for k in columns))
    print()
    for item in report["pending"]:
        print(
            f"Pending #{item['id']} {item['sender']}: {item['text']} — {item['question']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Turn a WhatsApp chat into a reviewed KES ledger using Azure OpenAI."
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "chat", type=Path, nargs="?", help="export (default data/chama.txt)"
    )
    source.add_argument(
        "--demo",
        action="store_true",
        help="use hand-labelled proposals for the sample offline",
    )
    parser.add_argument(
        "--treasurer",
        default="Wanjiku",
        help="exact sender authorised to confirm loans",
    )
    parser.add_argument(
        "--no-input", action="store_true", help="leave uncertain messages pending"
    )
    parser.add_argument("--output", type=Path, default=Path("out/ledger.json"))
    args = parser.parse_args()
    chat = args.chat or Path("data/chama.txt")
    demo = Path("data/demo.json")
    try:
        if args.output.resolve() in {
            chat.resolve(),
            demo.resolve(),
            Path(".env").resolve(),
        }:
            raise ValueError("Choose an output path different from the input.")
        messages = read_messages(chat.read_text(encoding="utf-8-sig"))
        if args.demo:
            print("Offline demo using hand-labelled proposals. No Azure call.")
            proposals = Extraction.model_validate_json(demo.read_bytes()).proposals
        else:
            load_dotenv(".env")
            proposals = extract(messages, args.treasurer)
        review = (lambda m, q: None) if args.no_input else ask
        report = reconcile(messages, proposals, args.treasurer, review)
        report["source"] = "offline demo" if args.demo else "Azure OpenAI"
        report["treasurer"] = args.treasurer
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    except APIStatusError as exc:
        parser.error(
            f"Azure returned HTTP {exc.status_code}. Check the endpoint, deployment, key and structured output support."
        )
    except ValidationError:
        parser.error("Invalid proposal data. No ledger written.")
    except OpenAIError as exc:
        parser.error(
            f"Azure extraction failed ({type(exc).__name__}). No ledger written."
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    display(report)
    print(f"Saved {args.output}")
