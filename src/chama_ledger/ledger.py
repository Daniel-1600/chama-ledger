"""Only reviewed or source-backed proposals can reach the ledger."""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass

from .extract import Message, Proposal


@dataclass
class Balance:
    pledged: int = 0
    paid: int = 0
    requested: int = 0
    approved: int = 0
    disbursed: int = 0
    repaid: int = 0

    def post(self, kind: str, amount: int) -> None:
        match kind:
            case "pledge":
                if self.pledged:
                    raise ValueError("Is this a correction to the existing pledge?")
                self.pledged = amount
            case "payment":
                self.paid += amount
            case "request":
                if self.requested:
                    raise ValueError("Which loan request should be kept?")
                self.requested = amount
            case "approval":
                if self.approved or amount != self.requested:
                    raise ValueError("Which pending request matches this approval?")
                self.approved = amount
            case "disbursement":
                if self.disbursed or amount != self.approved:
                    raise ValueError("Which approved loan matches this transfer?")
                self.disbursed = amount
            case "repayment":
                if self.repaid + amount > self.disbursed:
                    raise ValueError(
                        "This exceeds the outstanding loan. What was repaid?"
                    )
                self.repaid += amount

    def summary(self) -> dict[str, int]:
        return dict(
            **asdict(self),
            pledge_due=max(0, self.pledged - self.paid),
            excess=max(0, self.paid - self.pledged),
            loan_due=self.disbursed - self.repaid,
        )


def check_source(m: Message, p: Proposal, treasurer: str, human: bool) -> None:
    if p.kind == "review" or p.question:
        raise ValueError(p.question or "What happened here?")
    text = m.text.casefold().replace("’", "'")
    if p.kind == "ignore":
        if not human and (
            p.amount is not None
            or p.replaces is not None
            or re.search(
                r"\d|\b(paid|sent|nimetuma|repaid|correction|approved|disbursed)\b",
                text,
            )
        ):
            raise ValueError("Does this message describe a transaction?")
        return
    if not p.member or not p.amount or p.amount < 0:
        raise ValueError("Which member and positive whole KES amount are confirmed?")
    if p.kind in ("approval", "disbursement"):
        if m.sender != treasurer:
            raise ValueError(
                "Only the treasurer can confirm this. Should it be ignored?"
            )
        if not human and not re.search(rf"\b{re.escape(p.member.lower())}\b", text):
            raise ValueError("Which borrower is named?")
    elif p.member != m.sender:
        raise ValueError("Can the sender confirm this is their own transaction?")
    if human:
        return

    numbers = re.findall(r"(?<![\d.,-])(\d{1,3}(?:,\d{3})+|\d+)(k?)\b(?![.,]\d)", text)
    amounts = [int(n.replace(",", "")) * (1000 if k else 1) for n, k in numbers]
    if amounts != [p.amount]:
        raise ValueError("What is the exact amount in KES?")
    if re.search(
        r"\b(unsure|maybe|whether|not|never|haven't|didn't|can't remember|pending|if)\b",
        text,
    ):
        raise ValueError("Can you confirm the transaction and its purpose?")
    correction = re.search(r"\b(correction|mistake|typo|instead|change it)\b", text)
    if bool(correction) != (p.replaces is not None):
        raise ValueError("Is this a correction? Which message does it replace?")
    if p.kind in ("payment", "repayment", "approval", "disbursement") and re.search(
        r"\?|\b(will|i'll|tomorrow|plan to|going to)\b", text
    ):
        raise ValueError("Has this actually happened?")
    if p.kind == "payment" and (
        re.search(r"\b(loan|repaid|repayment|borrow)\b", text)
        or not re.search(
            r"\b(contribution|contributed|pledge|savings|mchango|paid)\b", text
        )
        or not re.search(
            r"\b(paid|sent|nimetuma|nimeongeza|contributed|is in|deposited)\b", text
        )
    ):
        raise ValueError("Was this a completed savings contribution?")
    if p.kind == "repayment" and not re.search(
        r"\b(repaid|repayment|paid back)\b", text
    ):
        raise ValueError("Was this a loan repayment?")
    if p.kind == "request" and not re.search(r"\b(loan|borrow|mkopo)\b", text):
        raise ValueError("Is this a loan request?")
    if p.kind == "pledge" and not re.search(
        r"\b(pledge|pledging|commit|naahidi)\b", text
    ):
        raise ValueError("Is this a pledge?")
    if p.kind == "approval" and not re.search(r"\b(approve|approved)\b", text):
        raise ValueError("Has the treasurer explicitly approved this request?")
    if p.kind == "disbursement" and not re.search(
        r"\b(sent|transferred|disbursed)\b", text
    ):
        raise ValueError("Was the loan actually sent?")


def balances(entries: list[Proposal]) -> dict[str, Balance]:
    accounts = {}
    for p in entries:
        accounts.setdefault(p.member, Balance()).post(p.kind, p.amount)
    return accounts


def apply(entries: list[Proposal], p: Proposal, human: bool) -> list[Proposal]:
    if p.kind == "ignore":
        return entries
    updated = entries.copy()
    if p.replaces is None:
        updated.append(p)
    else:
        matches = [e for e in entries if e.member == p.member and e.kind == p.kind]
        if not human and len(matches) > 1:
            ids = ", ".join(f"#{e.id}" for e in matches)
            raise ValueError(f"Which {p.kind} does this correct ({ids})?")
        for i, original in enumerate(entries):
            if original.id == p.replaces and (original.member, original.kind) == (
                p.member,
                p.kind,
            ):
                updated[i] = p
                break
        else:
            raise ValueError(
                "Which active entry of this member and type is being corrected?"
            )
    # Replaying in the original order checks downstream loans after corrections.
    balances(updated)
    return updated


def verify(entries: list[Proposal], members: dict[str, dict]) -> dict:
    totals = {
        key: sum(row[key] for row in members.values()) for key in Balance().summary()
    }
    journal = Counter()
    for p in entries:
        journal[p.kind] += p.amount
    for kind, column in [
        ("payment", "paid"),
        ("pledge", "pledged"),
        ("request", "requested"),
        ("approval", "approved"),
        ("disbursement", "disbursed"),
        ("repayment", "repaid"),
    ]:
        if totals[column] != journal[kind]:
            raise ValueError(f"Reconciliation failed for {column}.")
    if totals["paid"] + totals["pledge_due"] != totals["pledged"] + totals["excess"]:
        raise ValueError("Pledges do not reconcile.")
    if totals["repaid"] + totals["loan_due"] != totals["disbursed"]:
        raise ValueError("Loans do not reconcile.")
    return totals


def reconcile(
    messages: list[Message],
    proposals: list[Proposal],
    treasurer: str,
    ask: Callable[[Message, str], Proposal | None],
) -> dict:
    if [p.id for p in proposals] != [m.id for m in messages]:
        raise ValueError(
            "Missing, duplicated or out-of-order proposal IDs. No ledger produced."
        )
    entries = []
    seen = set()
    pending = []
    decisions = []
    for m, p in zip(messages, proposals, strict=True):
        key = (m.sender, m.text.strip().casefold())
        human = False
        while True:
            try:
                check_source(m, p, treasurer, human)
                if key in seen and not human and p.kind != "ignore":
                    raise ValueError(
                        "Repeated message. Is this a separate transaction?"
                    )
                entries = apply(entries, p, human)
                if p.kind != "ignore":
                    seen.add(key)
                decisions.append(dict(**p.model_dump(), human=human))
                break
            except ValueError as exc:
                question = str(exc)
                answer = ask(m, question)
                if answer is None:
                    pending.append(dict(**asdict(m), question=question))
                    break
                p = answer
                human = True
    members = {
        name: account.summary() for name, account in sorted(balances(entries).items())
    }
    return {
        "status": "draft" if pending else "complete",
        "members": members,
        "totals": verify(entries, members),
        "pending": pending,
        "active_ids": [p.id for p in entries],
        "decisions": decisions,
    }
