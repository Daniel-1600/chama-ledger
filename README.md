# Chama Ledger

A Python CLI that turns a Kenyan savings group's WhatsApp chat into a per-member ledger in KES. Azure OpenAI reads English and Swahili messages. Python checks proposed entries, asks for clarification and calculates the balances.

The [fictional export](data/chama.txt) contains 60 messages from eight members of Umoja. It covers pledges, contributions, loan requests, approvals, disbursements, repayments and corrections.

## When a message needs clarification

Faith wrote “Sent mine.” During `make run`, GPT-6 Luna asked how much she sent and what it was for. Njeri sent KES 500 but couldn't remember whether it was savings or a loan repayment, so the model asked about that too. The CLI waits for a person to confirm the details before recording either transfer.

In this run both questions were deferred by pressing Enter. The CLI still printed the draft ledger, reconciled the recorded totals, listed the two pending questions and saved `out/azure.json`.

![make run asking about Faith’s message #21 and Njeri’s message #35, then printing the draft contributions and loans tables with both questions pending](docs/make-run.png)

## Try it without Azure

From the repository root, use Python 3.11+, [uv](https://docs.astral.sh/uv/) and GNU Make. Run `make` by itself to see the shortcuts.

```sh
make setup
make demo
```

The demo uses [hand-labelled proposals](data/demo.json) in place of the Azure call. It runs the same validation, review and reconciliation code. The report in `out/ledger.json` is a **draft**. Two transfers still need clarification.

Use `make open` to open the most recent demo or Azure report in VS Code. This requires the `code` command on your PATH. If you don't have Make, you can run the demo directly with `uv run --locked chama-ledger --demo --no-input`.

| Sample draft | KES |
| --- | ---: |
| Pledged | 21,000 |
| Contributions recorded | 19,750 |
| Unpaid pledges | 1,250 |
| Loans approved | 14,000 |
| Loans disbursed | 10,000 |
| Loan repayments | 2,000 |
| Outstanding principal | 8,000 |

## Run with Azure OpenAI

Choose a deployment that supports [structured outputs with Chat Completions](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs?view=foundry-classic). Copy `.env.example` to `.env` and fill in the following settings. Existing shell variables take precedence.

| Setting | Value |
| --- | --- |
| `AZURE_OPENAI_ENDPOINT` | Resource URL such as `https://my-resource.openai.azure.com` |
| `AZURE_OPENAI_DEPLOYMENT` | The name assigned to your deployment in Azure |
| `AZURE_OPENAI_API_KEY` | A key for that resource |

```sh
make run
```

`make run` asks for clarification interactively. Use `make draft` to leave unclear entries pending without prompts. Both write to `out/azure.json`. To use a different export or treasurer, run `make run CHAT=data/other.txt TREASURER=Amina`.

The client uses the Azure OpenAI v1 endpoint. It sends the message IDs, senders, bodies and treasurer name in one request. Use fictional or authorised data. Keep the key in your environment or the ignored `.env` file. A live run can incur charges and may ask different questions from the demo. If extraction fails, the CLI exits without replacing the report.

## Review a transaction

Run `make review` to answer the two offline sample questions interactively.

- **#21** Faith says “Sent mine.” Ask her for the amount and purpose. If she confirms a separate KES 750 contribution, enter `payment 750`.
- **#35** Njeri mentions KES 500 but is unsure of its purpose. If she confirms it was savings, enter `payment 500`.

Those answers are hypothetical. With both confirmations, recorded contributions reach KES 21,000 and the report becomes complete. Press Enter to defer a question or type `ignore` to explicitly dismiss a message. Use `--no-input` to defer all questions. Pending entries stay outside the totals. Rerun interactively to resolve them. Each run rebuilds the report from the chat.

Other valid answers include `pledge 2000`, `request 3000`, `repayment 500`, `approval 3000 Amina` and `disbursement 3000 Amina`. To correct an earlier contribution, enter `payment 1000 #12`. Only the configured treasurer can report an approval or disbursement.

## How it works

1. [extract.py](src/chama_ledger/extract.py) gives each line an ID and asks Azure for a structured proposal per message. The IDs must match the input exactly.
2. [ledger.py](src/chama_ledger/ledger.py) validates each proposal against its source, replays corrections and checks totals. See [How I prevent wrong entries](SAFETY.md).
3. [The CLI](src/chama_ledger/__init__.py) asks for missing details and writes the ledger. In the JSON, `decisions` records accepted and dismissed messages, `human` marks manual decisions, `active_ids` identifies entries counted in the balances and `pending` lists open questions.

Two useful examples are Brian's correction on line 13, which replaces his KES 1,200 contribution with KES 1,000, and Kamau's KES 4,000 approval on line 40. Kamau owes zero because the group hasn't sent the money.

## Scope and tests

The parser expects one UTF-8 message per line in `DD/MM/YYYY, HH:MM - Name: text` format and uses line order. The sample covers one contribution cycle, one pledge and at most one loan per member. Amounts are whole KES. There is no opening balance, interest or partial loan disbursement. Sender names identify members. Real transfers still need independent confirmation.

```sh
make test
```

Tests cover the sample, interactive review, corrections, duplicates, loan rules, inconsistent totals and the Azure SDK request using an in-memory HTTP response. They require no Azure credentials.
