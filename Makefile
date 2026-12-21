.DEFAULT_GOAL := help
.PHONY: help setup demo review run draft open test

CHAT ?= data/chama.txt
TREASURER ?= Wanjiku
LEDGER = uv run --locked chama-ledger
AZURE = $(LEDGER) "$(CHAT)" --treasurer "$(TREASURER)" --output out/azure.json

help:
	@printf '%s\n' \
		'  make setup   Install dependencies from uv.lock' \
		'  make demo    Run the offline sample without prompts' \
		'  make review  Answer the offline sample questions' \
		'  make run     Run Azure OpenAI with interactive review (billable)' \
		'  make draft   Run Azure OpenAI without prompts (billable)' \
		'  make open    Open the latest ledger in VS Code' \
		'  make test    Run the offline tests'

setup:
	uv sync --locked

demo:
	$(LEDGER) --demo --no-input

review:
	$(LEDGER) --demo

run:
	$(AZURE)

draft:
	$(AZURE) --no-input

open:
	@report=out/ledger.json; \
	if [ out/azure.json -nt "$$report" ]; then report=out/azure.json; fi; \
	if [ ! -f "$$report" ]; then echo 'Run make demo or make run first.' >&2; exit 1; fi; \
	code --reuse-window "$$report"

test:
	uv run --locked pytest -q
