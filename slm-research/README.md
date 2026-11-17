# Three-model technical dataset review pilot

## Scope and safety
- Uses only `data/final_dataset/training_candidates.jsonl`.
- Does not read or modify validation/test files.
- Selects 10 existing + 10 Track C + 10 Track D. It stops if source classification is not reliable.
- Requires all three API keys for an all-reviewer run; it never treats two reviews as a three-reviewer decision.
- AI agreement is not proof of correctness. `pass_candidate` is not final training approval.
- Remove personal identifiers, secrets, proprietary code and confidential content before sending data to external APIs.

## Install (PowerShell, from project root)
```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```
Fill the three API keys and check that the model IDs in `.env` are enabled for your accounts. Claude is not ready yet; do not run the all-reviewer pilot until you have its API key.

## Run
```powershell
python scripts/select_pilot.py
python scripts/run_ai_review.py --reviewer all
python scripts/aggregate_reviews.py
```

If selection fails, check the source metadata/ID prefixes in the training JSONL and edit `source_rules` in `configs_review_config.json`. Do not force an unbalanced or uncertain sample.

## Outputs
`data/ai_technical_review/pilot_30.jsonl`
`data/ai_technical_review/individual_reviews/{claude,openai,gemini}.jsonl`
`data/ai_technical_review/aggregated_reviews.jsonl`
`data/ai_technical_review/human_review_queue.jsonl`
`data/ai_technical_review/review_report.json`

The runner is sequential, skips successful records on rerun, retries failed requests and limits response tokens. Costs depend on actual input/output tokens and provider pricing; check current pricing and account limits before running.
