import json
import sys
from pathlib import Path

import pytest

from chama_ledger import main


def test_offline_sample(monkeypatch, tmp_path):
    out = tmp_path / "draft.json"
    monkeypatch.setattr(
        sys, "argv", ["chama-ledger", "--demo", "--no-input", "--output", str(out)]
    )
    main()
    draft = json.loads(out.read_text())
    assert draft["source"] == "offline demo"
    assert draft["status"] == "draft"
    assert [item["id"] for item in draft["pending"]] == [21, 35]
    assert len(draft["decisions"]) == 58
    assert len(Path("data/chama.txt").read_text().splitlines()) == 60
    assert draft["totals"] == {
        "pledged": 21000,
        "paid": 19750,
        "pledge_due": 1250,
        "excess": 0,
        "requested": 16000,
        "approved": 14000,
        "disbursed": 10000,
        "repaid": 2000,
        "loan_due": 8000,
    }
    assert draft["members"]["Brian"]["paid"] == 2000
    assert draft["members"]["Kamau"]["approved"] == 4000
    assert draft["members"]["Kamau"]["loan_due"] == 0
    assert draft["members"]["Faith"]["approved"] == 0
    assert draft["members"]["Mercy"]["loan_due"] == 3500
    assert set(draft["active_ids"]).isdisjoint({5, 12, 43, 50})


def test_interactive_review_retries_invalid_answers(monkeypatch, tmp_path):
    answers = iter(["bad input", "repayment 800", "payment 750", "ignore"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    out = tmp_path / "reviewed.json"
    monkeypatch.setattr(sys, "argv", ["chama-ledger", "--demo", "--output", str(out)])
    main()
    report = json.loads(out.read_text())
    assert report["status"] == "complete"
    assert report["totals"]["paid"] == 20500
    assert report["totals"]["pledge_due"] == 500
    assert [row["id"] for row in report["decisions"] if row["human"]] == [21, 35]


def test_demo_rejects_other_chat(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["chama-ledger", "other.txt", "--demo"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
