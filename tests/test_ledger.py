import pytest

from chama_ledger.extract import Message, Proposal, read_messages
from chama_ledger.ledger import Balance, reconcile, verify


def event(n, kind, amount, member="Faith", replaces=None):
    return Proposal(
        id=n, kind=kind, amount=amount, member=member, replaces=replaces, question=None
    )


def run(*pairs, ask=lambda message, question: None):
    messages, proposals = zip(*pairs)
    return reconcile(list(messages), list(proposals), "Wanjiku", ask)


@pytest.mark.parametrize(
    "chat", ["", "missing sender", "01/12/26, 08:00 - Faith: Hi\ntruncated"]
)
def test_malformed_export_fails_closed(chat):
    with pytest.raises(ValueError):
        read_messages(chat)


@pytest.mark.parametrize("ids", [[1], [1, 1], [2, 1], [1, 2, 3]])
def test_every_message_requires_one_proposal_in_order(ids):
    messages = [Message(i, "Faith", "Hi") for i in [1, 2]]
    with pytest.raises(ValueError, match="proposal IDs"):
        reconcile(messages, [event(i, "ignore", None) for i in ids], "Wanjiku", None)


@pytest.mark.parametrize(
    "body,proposal",
    [
        ("Paid 500", event(1, "payment", 5000)),
        ("Paid 500", event(1, "payment", 500, "Mercy")),
        ("Paid 500", event(1, "ignore", None)),
        ("Paid -500", event(1, "payment", 500)),
        ("Paid 1.5k", event(1, "payment", 5)),
        ("I pledge 500", event(1, "payment", 500)),
        ("I will have paid 500 tomorrow", event(1, "payment", 500)),
        ("Repaid 500", event(1, "payment", 500)),
        ("Paid 500 plus 300", event(1, "payment", 500)),
        ("I haven't paid 500", event(1, "payment", 500)),
        ("Sent mine", event(1, "payment", 750)),
        ("Sent 500", event(1, "payment", 500)),
        ("Sent mine", event(1, "ignore", None)),
        ("Correction, paid 500", event(1, "payment", 500)),
        ("Paid 500", event(1, "payment", 500, replaces=1)),
    ],
)
def test_unsupported_proposal_never_posts(body, proposal):
    report = run((Message(1, "Faith", body), proposal))
    assert report["status"] == "draft"
    assert report["active_ids"] == []
    assert report["pending"][0]["question"]
    assert not any(report["totals"].values())


def test_correction_keeps_audit_trail_and_rejects_foreign_target():
    report = run(
        (Message(1, "Faith", "Paid 2k"), event(1, "payment", 2000)),
        (
            Message(2, "Amina", "Correction, paid 100"),
            event(2, "payment", 100, "Amina", 1),
        ),
        (
            Message(3, "Faith", "Correction, paid 1,000"),
            event(3, "payment", 1000, replaces=1),
        ),
    )
    assert report["active_ids"] == [3]
    assert report["pending"][0]["id"] == 2
    assert report["totals"]["paid"] == 1000
    assert report["decisions"][1]["replaces"] == 1


def test_ambiguous_correction_requires_human_target():
    report = run(
        (Message(1, "Faith", "Paid 500"), event(1, "payment", 500)),
        (Message(2, "Faith", "Paid 700"), event(2, "payment", 700)),
        (
            Message(3, "Faith", "Correction, paid 600"),
            event(3, "payment", 600, replaces=1),
        ),
    )
    assert report["active_ids"] == [1, 2]
    assert "#1, #2" in report["pending"][0]["question"]


def test_duplicate_needs_confirmation():
    pairs = [
        (Message(i, "Faith", "Paid 500"), event(i, "payment", 500)) for i in (1, 2)
    ]
    assert run(*pairs)["totals"]["paid"] == 500
    confirmed = run(*pairs, ask=lambda m, q: event(m.id, "payment", 500))
    assert confirmed["totals"]["paid"] == 1000
    assert confirmed["decisions"][1]["human"]


def test_loan_authority_sequence_and_replay():
    report = run(
        (Message(1, "Faith", "Request loan of 2k"), event(1, "request", 2000)),
        (Message(2, "Amina", "Faith approved 2k"), event(2, "approval", 2000)),
        (Message(3, "Wanjiku", "Amina approved 2k"), event(3, "approval", 2000)),
        (Message(4, "Wanjiku", "Faith approved 3k"), event(4, "approval", 3000)),
        (Message(5, "Wanjiku", "Faith approved 2k"), event(5, "approval", 2000)),
        (Message(6, "Faith", "Repaid 500"), event(6, "repayment", 500)),
        (
            Message(7, "Wanjiku", "Disbursed 2k to Faith"),
            event(7, "disbursement", 2000),
        ),
        (Message(8, "Faith", "Repaid 500"), event(8, "repayment", 500)),
        (Message(9, "Faith", "Repaid 1600"), event(9, "repayment", 1600)),
        (
            Message(10, "Faith", "Correction, loan of 1k"),
            event(10, "request", 1000, replaces=1),
        ),
    )
    assert report["active_ids"] == [1, 5, 7, 8]
    assert report["totals"]["loan_due"] == 1500
    assert report["totals"]["requested"] == 2000
    assert report["totals"]["paid"] == 0


@pytest.mark.parametrize("column", ["paid", "pledge_due", "loan_due"])
def test_inconsistent_totals_stop_publication(column):
    summary = Balance(pledged=500).summary()
    summary[column] += 1
    with pytest.raises(ValueError, match="reconcil|Reconciliation"):
        verify([event(1, "pledge", 500)], {"Faith": summary})
