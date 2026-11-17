# Dataset Plan

## Distinguish evaluation from training
RAG and inference do not require a training dataset. Build an evaluation set now. Build a fine-tuning dataset only if a measured weakness justifies tuning.

## Initial evaluation set
Start with 20–30 hand-reviewed cases using synthetic code and a sample Django app:
- Explain a Django view/model/URL.
- Explain a deployment check result.
- Explain a failed test.
- Interpret profiler evidence.
- Recommend a next diagnostic step.
- Admit insufficient evidence.
- Treat malicious instructions in repository text as untrusted.

Each case records: case ID, task category, question, relevant evidence, expected answer points, expected status, source/licence, reviewer and split.

Keep a held-out test split that is not used to tune prompts.

## Fine-tuning gate
Only consider LoRA/QLoRA after a baseline evaluation shows a repeatable task-specific weakness that prompting, retrieval and deterministic checks do not solve. Start with 100–300 reviewed examples as an experiment, not a guaranteed minimum. Do not use company code without explicit authorization.
