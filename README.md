# PLE Engineering Agent Harness (`ple-eng-harness`)

An open-source (Apache 2.0) engineering agent harness for **Physical-Engineering's Last Exam (PLE)**.

## Architecture (v4 default)

Built on top of the PLE `custom-openai` reference transport (streaming, MCP discovery, Claude prompt caching, Gemini thought signatures, GPT-6 Responses fallback, and adaptive context compaction). Phases are ablation-ready via `env:` flags in `submission.yaml`.

**Default v4** (`ENABLE_ENGINEERING_PROMPT=1`, `ENABLE_WARM_GATE=1`, `ENABLE_IMAGE_READ=1`, `ENABLE_PLANNER=0`, `ENABLE_VERIFIER=0`, `MAX_VERIFY_ROUNDS=1`):

1. **Engineering Execution Loop** — Code-first worker with `bash`, `read_file`, `write_file`, `edit_file`, full MCP tools, and optional multimodal `inspect_image` for visually reading rendered PDF drawings, CAD plots, and charts. The worker keeps a persistent ledger (`/tmp/work/ledger.json`) and a single-source solver (`/tmp/work/solve.py` → `master_results.json`).
2. **Warm-Cache Hard-Gate QA** — Still in the same prefix-cached context, the worker runs `/tmp/work/qa_gate.py` covering deliverable parse integrity (including `ifcopenshell` Express/schema and `IfcRelAggregates` / `IfcRelDefinesByProperties` checks when an `.ifc` is produced), spatial/clash/connectivity, cross-deliverable numerical parity, and 100% source-file / `G=1` hard-constraint coverage.

**Optional cold ablations** (off by default; not used in the submitted v4 config):

- **Planner** (`ENABLE_PLANNER=1`): read-only intake & constraint register in a fresh phase.
- **Verifier** (`ENABLE_VERIFIER=1`, `MAX_VERIFY_ROUNDS` default `1`): a fresh-context Engineer-of-Record reviewer that returns `PASS` or numbered defects for bounded fix rounds. An empty or blank verifier verdict is **not** treated as a pass.

Setting all `ENABLE_*` flags to `"0"` reproduces the clean single-loop `custom-openai` baseline.

Reasoning effort is model-aware (`REASONING_EFFORT` overrides): `max` for Claude / GLM / GPT-6 / DeepSeek-V4, `xhigh` for Gemini Helium / Neon / Hydrogen, `high` otherwise. The submitted `model_api` remains `google-cloud/glm-5.2`.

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

Offline harness unit tests (no network, no model API calls):

```bash
python3 -m py_compile serve.py prompts.py taskbridge.py
python3 -m unittest test_harness.py
```

## License

Apache 2.0 (see `LICENSE`).
