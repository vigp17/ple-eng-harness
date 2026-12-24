# Copyright 2026
# Licensed under the Apache License, Version 2.0 (see LICENSE).

"""Offline unit tests for harness helpers (no network, no model API calls)."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

import prompts
import serve

ROOT = Path(__file__).resolve().parent

TASK_NAME_FRAGMENTS = (
    "data-center-site-model",
    "data-hall-mep-routing",
    "data-hall-mep-routing-offset",
    "data-hall-device-takeoff",
)


class IsPassTests(unittest.TestCase):

  def test_explicit_pass_variants(self):
    for verdict in (
        "PASS",
        "pass",
        " Pass ",
        "**PASS**",
        "`PASS`",
        "# PASS",
        "PASS.",
        "PASS\n",
    ):
      with self.subTest(verdict=verdict):
        self.assertTrue(serve._is_pass(verdict))

  def test_empty_and_whitespace_are_not_pass(self):
    for verdict in ("", " ", "\n", "\t", "   \r\n", "*_`#. \n"):
      with self.subTest(verdict=repr(verdict)):
        self.assertFalse(serve._is_pass(verdict))

  def test_none_is_not_pass(self):
    self.assertFalse(serve._is_pass(None))  # type: ignore[arg-type]

  def test_fail_and_non_pass_text(self):
    for verdict in (
        "FAIL",
        "FAILED",
        "PASSED",
        "NOT PASS",
        "PASS extra",
        "defects found",
        "0",
    ):
      with self.subTest(verdict=verdict):
        self.assertFalse(serve._is_pass(verdict))


class ReasoningEffortTests(unittest.TestCase):

  def test_env_override_wins_including_xhigh(self):
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/glm-5.2", "xhigh"),
        "xhigh",
    )
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/gemini-4-carbon", "low"),
        "low",
    )
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/gemini-helium", "  high  "),
        "high",
    )

  def test_blank_env_falls_through_to_family_default(self):
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/glm-5.2", ""),
        "max",
    )
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/glm-5.2", "   "),
        "max",
    )
    self.assertEqual(
        serve.resolve_reasoning_effort("google-cloud/claude-opus-5-5", ""),
        "max",
    )

  def test_none_env_value_reads_os_environ(self):
    with mock.patch.dict(os.environ, {"REASONING_EFFORT": "xhigh"}):
      self.assertEqual(
          serve.resolve_reasoning_effort("google-cloud/glm-5.2", None),
          "xhigh",
      )
    with mock.patch.dict(os.environ, {"REASONING_EFFORT": ""}):
      self.assertEqual(
          serve.resolve_reasoning_effort("google-cloud/glm-5.2", None),
          "max",
      )

  def test_xhigh_defaults_for_helium_neon_hydrogen(self):
    for model in (
        "google-cloud/gemini-helium",
        "google-cloud/gemini-4-neon",
        "google-cloud/gemini-4-hydrogen",
        "gemini-helium",
    ):
      with self.subTest(model=model):
        self.assertEqual(serve.resolve_reasoning_effort(model, ""), "xhigh")

  def test_other_gemini_and_unknown_default_high(self):
    for model in (
        "google-cloud/gemini-4-carbon",
        "google-cloud/gemini-4-argon",
        "google-cloud/gemini-3.8-flash",
        "google-cloud/gemma-4-26b",
        "some-other-model",
        "",
    ):
      with self.subTest(model=model):
        self.assertEqual(serve.resolve_reasoning_effort(model, ""), "high")

  def test_max_effort_families(self):
    for model in (
        "google-cloud/glm-5.2",
        "google-cloud/claude-opus-5-5",
        "gpt-6",
        "deepseek-v4-pro",
    ):
      with self.subTest(model=model):
        self.assertEqual(serve.resolve_reasoning_effort(model, ""), "max")


class PromptAndConfigInvariantTests(unittest.TestCase):

  def test_ifc_qa_in_worker_and_warm_gate_prompts(self):
    blob = prompts.ENGINEERING_WORKER_SYSTEM + "\n" + prompts.WARM_GATE_PROMPT
    for needle in (
        "ifcopenshell",
        "ifcopenshell.validate",
        "IfcRelAggregates",
        "RelatedObjects",
        "IfcRelDefinesByProperties",
        "RelatingPropertyDefinition",
    ):
      with self.subTest(needle=needle):
        self.assertIn(needle, blob)

  def test_feasibility_first_constraint_extraction(self):
    worker = prompts.ENGINEERING_WORKER_SYSTEM
    for needle in (
        "/tmp/work/ledger.json",
        "source_file",
        "revision-override",
        "governing limit",
        "load/operating scenarios",
        "margin >= 0",
        "feasibility-first",
        "100% of extracted hard constraints",
        "/tmp/work/solve.py",
        "Never silently drop",
    ):
      with self.subTest(needle=needle):
        self.assertIn(needle, worker)

  def test_warm_gate_reparses_deliverables_and_checks_units(self):
    gate = prompts.WARM_GATE_PROMPT
    for needle in (
        "file-existence checks are not enough",
        "re-open and re-parse",
        "openpyxl",
        "pandas",
        "pypdf",
        "pdftotext",
        "ezdxf",
        "ifcopenshell",
        "/tmp/work/master_results.json",
        "IfcSIUnit",
        "bounding boxes",
        "1000",
        "sheets/columns/registers",
    ):
      with self.subTest(needle=needle):
        self.assertIn(needle, gate)

  def test_conditional_inspect_image_guidance(self):
    for blob in (prompts.ENGINEERING_WORKER_SYSTEM, prompts.WARM_GATE_PROMPT):
      with self.subTest(prompt=blob[:40]):
        self.assertIn("when `inspect_image` is available", blob)
        self.assertIn("revision clouds", blob)

  def test_inspect_image_gated_by_vision_models(self):
    src = (ROOT / "serve.py").read_text()
    self.assertIn("VISION_MODELS", src)
    self.assertIn("MODEL_SUPPORTS_VISION", src)
    self.assertIn(
        'ENABLE_IMAGE_READ = _env_flag("ENABLE_IMAGE_READ", "1") and MODEL_SUPPORTS_VISION',
        src,
    )
    self.assertIn("if allow_image_read:", src)
    self.assertIn("base_tools.append(IMAGE_TOOL)", src)
    self.assertIn('if not self.allow_image_read:', src)
    self.assertIn('return "error: inspect_image is disabled"', src)
    self.assertEqual(
        serve.VISION_MODELS,
        ("gemini", "claude", "gpt-4", "gpt-5", "gpt-6"),
    )

  def test_prompts_do_not_name_competition_tasks(self):
    blob = "\n".join((
        prompts.BASELINE_SYSTEM,
        prompts.ENGINEERING_WORKER_SYSTEM,
        prompts.WARM_GATE_PROMPT,
        prompts.PLANNER_SYSTEM,
        prompts.VERIFIER_SYSTEM,
        prompts.SUMMARY_PROMPT,
        (ROOT / "README.md").read_text(),
    )).lower()
    for name in TASK_NAME_FRAGMENTS:
      with self.subTest(name=name):
        self.assertNotIn(name, blob)

  def test_submission_yaml_v4_flags_and_model(self):
    text = (ROOT / "submission.yaml").read_text()
    self.assertIn("model_api: google-cloud/glm-5.2", text)
    self.assertIn('ENABLE_WARM_GATE: "1"', text)
    self.assertIn('ENABLE_PLANNER: "0"', text)
    self.assertIn('ENABLE_VERIFIER: "0"', text)
    self.assertIn('MAX_VERIFY_ROUNDS: "1"', text)
    self.assertIn('ENABLE_ENGINEERING_PROMPT: "1"', text)

  def test_docs_and_code_use_max_verify_rounds_1(self):
    serve_src = (ROOT / "serve.py").read_text()
    readme = (ROOT / "README.md").read_text()
    prompts_src = (ROOT / "prompts.py").read_text()
    self.assertIn('MAX_VERIFY_ROUNDS", "1"', serve_src)
    self.assertNotIn("MAX_VERIFY_ROUNDS=2", serve_src)
    self.assertNotIn("MAX_VERIFY_ROUNDS=2", readme)
    self.assertNotIn("MAX_VERIFY_ROUNDS=2", prompts_src)
    self.assertIn("ENABLE_WARM_GATE", readme)
    self.assertIn("ENABLE_PLANNER=0", readme)
    self.assertIn("ENABLE_VERIFIER=0", readme)
    self.assertIn("feasibility-first", readme)
    self.assertIn("unit-consistency", readme)
    self.assertIn("re-opens and re-parses", readme)


if __name__ == "__main__":
  unittest.main()
