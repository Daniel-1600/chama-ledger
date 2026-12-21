# How I prevent wrong entries

I treat each model response as a proposal. Before recording it, I check the sender, the amount written in the message and the type of transaction. If someone says “Sent mine”, the CLI asks for the amount and purpose. Unresolved items stay out of the totals and keep the ledger in draft.

A correction must point to an active entry for the same person and transaction type. I keep the original decision for audit and recalculate from the corrected entries. For loans, the treasurer must confirm approval and disbursement separately. Only money sent creates debt.

Before saving, I compare the sum of active entries with the member totals and check two equations.

- Contributions + unpaid pledges = pledges + excess contributions
- Principal outstanding + repayments = disbursements

A mismatch stops the report. These checks catch accounting errors. A plausible message can still be false or misclassified, so a treasurer should compare the ledger with transfer records before relying on it.
