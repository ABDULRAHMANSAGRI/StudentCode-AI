# Dataset audit — 2026-10-20

## Scope

Audit of the supplied `private_performance_slm.zip`. The checks below describe the files in that archive, not any files currently on the user's computer beyond the archive contents.

## Verified findings

- `configs/dataset_schema.json` defines the record contract. The existing master candidate file contains 100 JSONL records with IDs `PERF-0001` through `PERF-0100`.
- `python scripts/validate_dataset.py` completed with `records=100 manifest_rows=100 structural_errors=0`.
- All 100 candidate records have `input.code = null`; they describe scenarios rather than supplying executable Python/Django code.
- All 100 records have `context.scenario_type = synthetic` and state that no real benchmark measurement is claimed.
- Category counts: `python_performance` 25; `django_performance` 20; `performance_evidence` 15; `optimization_validation` 15; `diagnostic_reasoning` 10; `deployment_readiness` 10; `privacy_safety` 5.
- Task counts: `diagnose` 55; `interpret_evidence` 15; `validate_optimization` 15; `assess_readiness` 10; `handle_sensitive_input` 5.
- The manifest has 100 rows. Every row is `source_type=synthetic`, `measurement_status=synthetic`, `verification_status=candidate`, and `split=unassigned`.
- The record-to-source map contains 100 mappings, all marked `reference_linked_provenance_unverified`. The source registry contains 28 URL entries; all have `reuse_decision=pending_review`, `license_or_terms=not_verified`, and `content_actually_used=not_recorded`.
- The 100 records cite 27 distinct URLs. A URL attached to a scenario does not by itself prove that text or code was copied from that source, that the source was reviewed, or that its reuse terms permit redistribution.
- The first 100 records' evidence descriptions are identical boilerplate. Their instructions are repeated by task template. Their summaries and recommendation actions are mostly distinct, but this does not substitute for content-level review.
- `evaluation/baseline_results.jsonl` contains one local model response with a recorded latency and environment. It is not, by itself, a validated model evaluation set because the archive does not establish a reviewed gold answer and scoring rubric for that run.
- `data/processed`, `data/splits`, `data/benchmarks`, `src`, and `tests` contain no files in the supplied archive. The platform's production implementation and real benchmark collection are not evidenced by this archive.

## Interpretation

The 100 records are structurally valid **synthetic candidate scenarios**, not a verified measured-performance dataset and not yet a training-ready dataset. Do not describe them as 100 real incidents, measured benchmark cases, or licensed source-derived examples. Keep them as candidate scenarios until they pass the review protocol.

## Main gaps before training

1. Add executable code or a specific evidence artifact to records whose task requires code or measured evidence.
2. For controlled benchmarks, collect local raw timing/profile artifacts, environment metadata, correctness tests, and the corresponding schema-valid record. Never fill timing values by estimation.
3. Review each source URL, actual source content used, applicable terms/license, attribution requirements, and provenance. Keep unresolved sources out of any redistribution or source-derived training export.
4. Review each expected answer for technical correctness, specificity, behavior preservation, evidence-index correctness, and whether its claims are supported by the input.
5. Deduplicate related scenarios and assign group-based train/validation/test splits only after review.
6. Keep `verification_status=candidate` and `split=unassigned` until the corresponding review gates are complete.

## First benchmark added by this audit package

`scripts/benchmark_membership.py` is a runner for a local list-membership versus set-membership microbenchmark. It uses the existing schema without modifying it. When run in the user's project environment, it measures actual timings on that machine, checks output equivalence, validates the generated record, and only then appends `PERF-0101` to the master candidate JSONL and manifest. The audit package deliberately does **not** include timings measured in the packaging environment as if they were the user's measurements.

## Validation boundary

Structural schema validation confirms record shape only. It does not prove that a diagnosis is correct, a source was used appropriately, a benchmark is reproducible, a performance claim is true, or a record is suitable for model training.
