# PLE Engineering Agent Harness (`ple-eng-harness`)

An open-source (Apache 2.0) multi-phase engineering agent harness for **Physical-Engineering's Last Exam (PLE)**.

## Architecture

Built on top of the PLE `custom-openai` reference transport (streaming, MCP discovery, Claude prompt caching, Gemini thought signatures, GPT-6 Responses fallback, and adaptive context compaction), this harness adds modular, ablation-ready engineering phases controlled via `env:` flags in `submission.yaml`:

1. **Phase 1 — Read-Only Intake & Constraint Register (`ENABLE_PLANNER=1`)**: Inventories the workspace and MCP apps, identifies superseding revisions/addenda, maps exact deliverable paths/formats, and builds an explicit hard-constraint register (`G=1` gate).
2. **Phase 2 — Engineering Execution Loop (`ENABLE_ENGINEERING_PROMPT=1`, `ENABLE_IMAGE_READ=1`)**: Code-first engineering worker with `bash`, `read_file`, `write_file`, `edit_file`, full MCP tools, and optional multimodal `inspect_image` for visually reading rendered PDF drawings, CAD plots, and charts.
3. **Phase 3 — Independent Adversarial QA Verifier (`ENABLE_VERIFIER=1`, `MAX_VERIFY_ROUNDS=2`)**: A fresh-context Engineer-of-Record reviewer inspects deliverables read-only, independently recomputes critical governing checks in Python, and returns `PASS` or numbered defects for bounded fix rounds.

Setting all `ENABLE_*` flags to `"0"` reproduces the clean single-loop `custom-openai` baseline for controlled ablations.

## Local Validation

From the root of the `ple` repository:

```bash
# Offline schema validation (no Docker required)
uv run python -m kit validate ../my-harness

# Full build + smoke + MCP check (requires Docker + model proxy/key)
uv run python -m kit check ../my-harness --env-file local.env

# Run dev set and export artifacts/
uv run python eval/run.py ../my-harness --env-file local.env
```

## License

Apache 2.0 (see `LICENSE`).
