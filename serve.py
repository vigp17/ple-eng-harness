# Copyright 2026
# Licensed under the Apache License, Version 2.0 (see LICENSE).

"""Modular Engineering Agent Harness for Physical-Engineering's Last Exam (PLE).

Built on the PLE custom-openai streaming/MCP/compaction engine and extended with
ablation-controlled engineering phases.

Default v4 (`ENABLE_WARM_GATE=1`, `ENABLE_PLANNER=0`, `ENABLE_VERIFIER=0`,
`MAX_VERIFY_ROUNDS=1`): warm-cache single-context execution, persistent ledger,
and hard-gate QA. Optional cold ablations:
  1. Phase 1 (ENABLE_PLANNER=1): Read-only Intake & Constraint Register.
  2. Phase 2 (ENABLE_ENGINEERING_PROMPT=1, ENABLE_IMAGE_READ=1): Code-first
     engineering execution loop with MCP tools and optional multimodal image
     inspection for rendered PDF drawings/CAD/plots.
  3. Phase 3 (ENABLE_VERIFIER=1, MAX_VERIFY_ROUNDS from env, default 1):
     Independent fresh-context Engineer-of-Record QA verifier with bounded
     worker fix rounds.

Setting ENABLE_PLANNER=0, ENABLE_VERIFIER=0, ENABLE_ENGINEERING_PROMPT=0,
ENABLE_IMAGE_READ=0, ENABLE_WARM_GATE=0 reproduces the single-loop
custom-openai baseline for controlled ablations.
"""

from __future__ import annotations

import asyncio
import base64
from collections import Counter
import json
import os
import posixpath
import re
import sys
import time
import types
from typing import Any

import openai
import prompts
import taskbridge

MODEL = os.environ.get("MODEL_NAME", "")
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
# Gemini 4 models that advertise `xhigh` reasoning (PLE kit: helium/neon/hydrogen).
XHIGH_EFFORT_MODELS = ("gemini-helium", "gemini-4-neon", "gemini-4-hydrogen")


def resolve_reasoning_effort(
    model: str,
    env_value: str | None = None,
) -> str:
  """Resolve `reasoning_effort` from `REASONING_EFFORT` or a model-family default.

  A non-blank env override always wins (so `REASONING_EFFORT=xhigh` works for
  any model). Otherwise: `max` for Claude / GLM / GPT-6 / DeepSeek-V4; `xhigh`
  for Gemini Helium / Neon / Hydrogen; `high` for remaining Gemini and others.
  """
  raw = os.environ.get("REASONING_EFFORT", "") if env_value is None else env_value
  override = (raw or "").strip()
  if override:
    return override
  m = model.lower()
  if any(k in m for k in MAX_EFFORT_MODELS):
    return "max"
  if any(k in m for k in XHIGH_EFFORT_MODELS):
    return "xhigh"
  return "high"


EFFORT = resolve_reasoning_effort(MODEL)
RESPONSES_MODELS = ("gpt-6",)
RESPONSES_ONLY = re.compile(
    r"/v1/responses|not supported.{0,80} in /v1/chat/completions"
)
CACHE_MARK = "claude" in MODEL.lower()


def default_compact_at(model_name: str) -> int:
  """Chooses a safe compaction threshold matched to the model's context window."""
  m = model_name.lower()
  if any(k in m for k in ("gpt-oss", "gemma", "llama")):
    return 90_000
  if any(k in m for k in ("gemini", "claude")):
    return 250_000
  return 170_000


_raw_compact = os.environ.get("COMPACT_AT_TOKENS", "auto").strip().lower()
COMPACT_AT_TOKENS = (
    default_compact_at(MODEL) if _raw_compact in ("", "auto") else int(_raw_compact)
)
TOOL_RESULT_CHARS = 30_000
DIRECT_MCP_CHARS = 40_000
MAX_TOOLS = 128
KEEP_RECENT_RESULTS = 12
FINISH_MARGIN_SEC = 180
RETRY_WAITS = (5, 15, 30, 60, 120)
MAX_IMAGE_BYTES = 4 * 1024 * 1024

# Modular ablation flags (all string env vars from submission.yaml).
def _env_flag(name: str, default: str = "1") -> bool:
  return os.environ.get(name, default).strip().lower() in ("1", "true", "yes")


ENABLE_ENGINEERING_PROMPT = _env_flag("ENABLE_ENGINEERING_PROMPT", "1")
ENABLE_PLANNER = _env_flag("ENABLE_PLANNER", "0")
ENABLE_VERIFIER = _env_flag("ENABLE_VERIFIER", "0")
ENABLE_WARM_GATE = _env_flag("ENABLE_WARM_GATE", "1")
VISION_MODELS = ("gemini", "claude", "gpt-4", "gpt-5", "gpt-6")
MODEL_SUPPORTS_VISION = any(m in MODEL.lower() for m in VISION_MODELS)
ENABLE_IMAGE_READ = _env_flag("ENABLE_IMAGE_READ", "1") and MODEL_SUPPORTS_VISION
PLAN_TIME_SHARE = float(os.environ.get("PLAN_TIME_SHARE", "0.08"))
VERIFY_TIME_SHARE = float(os.environ.get("VERIFY_TIME_SHARE", "0.18"))
MAX_VERIFY_ROUNDS = int(os.environ.get("MAX_VERIFY_ROUNDS", "1"))
PLAN_MAX_TURNS = int(os.environ.get("PLAN_MAX_TURNS", "12"))
VERIFY_MAX_TURNS = int(os.environ.get("VERIFY_MAX_TURNS", "18"))
WARM_GATE_MAX_PASSES = int(os.environ.get("WARM_GATE_MAX_PASSES", "1"))
WARM_GATE_MAX_TURNS = int(os.environ.get("WARM_GATE_MAX_TURNS", "25"))
MIN_STEP_SEC = int(os.environ.get("MIN_STEP_SEC", "180"))
MIN_MULTI_PHASE_SEC = int(os.environ.get("MIN_MULTI_PHASE_SEC", "900"))

CONTEXT_FULL = re.compile(
    r"context.?(length|window|size|limit)|maximum context|too many"
    r" tokens|prompt is too long|maximum prompt length"
    r"|(input|prompt|request|messages?)\b[^.]{0,40}(too long|exceed)"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
WINDOW_RE = re.compile(
    r"maximum context length (?:is |of )?(\d+)"
    r"|context (?:window|length|size)(?: limit)?(?: is| of)? (\d+)"
    r"|tokens? > (\d+) maximum|maximum number of tokens allowed \((\d+)\)"
    r"|maximum prompt length is (\d+)",
    re.I,
)
PROMPT_RE = re.compile(
    r"(\d+) input tokens|(\d+) in the messages|prompt is too long: (\d+)"
    r"|input token count \((\d+)\)|request contains (\d+) tokens",
    re.I,
)
VISION_UNSUPPORTED = re.compile(
    r"image|vision|multimodal|image_url|content.*array|unsupported.*type",
    re.I,
)
CONTROL_TOKEN_LEAK = re.compile(
    r"<\|(?:channel|message|call|constrain|start|end|assistant|analysis|commentary)\|>",
    re.I,
)
MIN_OUTPUT = 1024
UNREAD_KEEP = 600
CONTEXT_MARGIN = 1024
UNSUPPORTED = re.compile(
    r"unsupported|unrecogni[sz]ed|unknown|not supported|does not support|not"
    r" (allowed|permitted)|extra (inputs|fields)|unexpected",
    re.I,
)
CALL_FIELDS = {"index", "id", "type", "function"}
FUNCTION_FIELDS = {"name", "arguments"}
DELTA_FIELDS = {
    "role",
    "content",
    "tool_calls",
    "function_call",
    "refusal",
    "audio",
    "annotations",
    "reasoning_content",
    "reasoning",
}
BAD_REQUEST = frozenset({
    "invalid_request_error",
    "context_length_exceeded",
    "invalid_value",
    "invalid_prompt",
})

client = openai.AsyncOpenAI(
    base_url=os.environ.get("MODEL_BASE_URL"),
    api_key=os.environ.get("MODEL_API_KEY") or "none",
    max_retries=0,
    timeout=900,
)


def tool(
    name: str, description: str, required: list[str], **properties: Any
) -> dict[str, Any]:
  """Builds an OpenAI function-tool definition dictionary."""
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": properties,
              "required": required,
          },
      },
  }


BASH_TOOL = tool(
    "bash",
    "Run a bash command in the task container and return its exit code and"
    " output. Each call starts a new shell in the working directory: only"
    " files persist between calls.",
    ["command"],
    command={"type": "string"},
    timeout_sec={
        "type": "integer",
        "description": "Stop the command after this many seconds (default 120).",
    },
)
READ_TOOL = tool(
    "read_file",
    "Read a text file from the task container.",
    ["path"],
    path={"type": "string"},
)
WRITE_TOOL = tool(
    "write_file",
    "Create or overwrite a file in the task container; parent directories"
    " are created.",
    ["path", "content"],
    path={"type": "string"},
    content={"type": "string"},
    append={
        "type": "boolean",
        "description": (
            "Add to the end of the file instead (write a large file in parts)."
        ),
    },
)
EDIT_TOOL = tool(
    "edit_file",
    "Replace exact text in a file. old_text must occur exactly once unless"
    " replace_all is true.",
    ["path", "old_text", "new_text"],
    path={"type": "string"},
    old_text={"type": "string"},
    new_text={"type": "string"},
    replace_all={"type": "boolean"},
)
IMAGE_TOOL = tool(
    "inspect_image",
    "Load a PNG, JPEG, or WEBP image file (<=4 MB) from the task container so"
    " you can visually inspect rendered PDF drawings, CAD plots, or figures.",
    ["path"],
    path={"type": "string"},
)
MCP_CATALOG_TOOLS = [
    tool(
        "mcp_find",
        "Show the description and parameters of the task's own tools that match"
        " a query.",
        ["query"],
        query={
            "type": "string",
            "description": "A tool name, or words describing what you need.",
        },
    ),
    tool(
        "mcp_call",
        "Run one of the task's own tools.",
        ["tool", "arguments"],
        tool={"type": "string", "description": "The tool's name as listed."},
        arguments={"type": "object"},
    ),
]


def clip(text: str, limit: int = TOOL_RESULT_CHARS) -> str:
  """Truncates `text` in the middle if it exceeds `limit` characters."""
  if len(text) <= limit:
    return text
  head = limit * 2 // 3
  return (
      f"{text[:head]}\n[... {len(text) - limit} characters cut"
      f" ...]\n{text[-(limit - head):]}"
  )


def parse_arguments(call: dict[str, Any]) -> dict[str, Any] | str:
  """Parses a tool call's arguments into a dict or returns an error string."""
  def reject(constant: str) -> None:
    raise ValueError(f"{constant} is not valid JSON")

  try:
    args = json.loads(call["arguments"] or "{}", parse_constant=reject)
    if not isinstance(args, dict):
      raise ValueError("the arguments must be a JSON object")
    call["arguments"] = (
        json.dumps(args, ensure_ascii=False)
        .encode("utf-8", "replace")
        .decode("utf-8")
    )
    return args
  except ValueError as exc:
    call["arguments"] = "{}"
    return (
        f"error: the arguments are not a valid JSON object ({exc}); send the"
        " call again"
    )


def unique_name(name: str, taken: Any) -> str:
  """Truncates `name` to 64 chars and appends `_2`, `_3`, ... if in `taken`."""
  candidate, n = name[:64], 1
  while candidate in taken:
    n += 1
    candidate = f"{name[:63 - len(str(n))]}_{n}"
  return candidate


def visible(text: str) -> str:
  """Strips `<think>...</think>` reasoning blocks from `text`."""
  return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S).strip()


def extra_fields(part: Any, known: set[str]) -> dict[str, Any]:
  fields = getattr(part, "model_extra", None) or {}
  return {k: v for k, v in fields.items() if k not in known and v is not None}


def thinking_blocks(
    blocks: list[dict[str, Any]], new: list[Any]
) -> list[dict[str, Any]]:
  out = [dict(b) for b in blocks]
  for b in new:
    if not isinstance(b, dict):
      continue
    last = out[-1] if out else None
    if (
        last is None
        or last.get("signature")
        or last.get("data")
        or b.get("data")
        or last.get("type") != b.get("type")
    ):
      out.append(dict(b))
      continue
    last["thinking"] = (last.get("thinking") or "") + (b.get("thinking") or "")
    if b.get("signature"):
      last["signature"] = b["signature"]
  return out


def merged(old: Any, new: Any, key: str = "") -> Any:
  if key == "thinking_blocks" and isinstance(new, list):
    return thinking_blocks(old if isinstance(old, list) else [], new)
  if isinstance(old, dict) and isinstance(new, dict):
    return {**old, **{k: merged(old.get(k), v, k) for k, v in new.items()}}
  if isinstance(old, list) and isinstance(new, list):
    return old + new
  return new


def signed(block: Any) -> bool:
  return isinstance(block, dict) and bool(
      block.get("signature") or block.get("data")
  )


def drop_thinking(
    message: dict[str, Any], unless: Any = lambda block: False
) -> dict[str, Any]:
  if isinstance(message.get("thinking_blocks"), list):
    message["thinking_blocks"] = [
        b for b in message["thinking_blocks"] if unless(b)
    ]
  fields = message.get("provider_specific_fields")
  if isinstance(fields, dict) and isinstance(
      fields.get("thinking_blocks"), list
  ):
    message["provider_specific_fields"] = {
        **fields,
        "thinking_blocks": [b for b in fields["thinking_blocks"] if unless(b)],
    }
  return message


def marked(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """Adds Claude prompt-caching breakpoints on system + newest message."""
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    elif isinstance(content, list) and content:
      copied = list(content)
      if isinstance(copied[-1], dict):
        copied[-1] = {**copied[-1], "cache_control": {"type": "ephemeral"}}
      out[i] = {**m, "content": copied}
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


def strip_images_from_messages(messages: list[dict[str, Any]]) -> int:
  """Replaces base64 image blocks in messages with compact text placeholders."""
  stripped = 0
  for m in messages:
    content = m.get("content")
    if not isinstance(content, list):
      continue
    new_parts = []
    changed = False
    for part in content:
      if isinstance(part, dict) and part.get("type") == "image_url":
        stripped += 1
        changed = True
        new_parts.append({
            "type": "text",
            "text": "[image omitted to save context or for text-only endpoint]",
        })
      else:
        new_parts.append(part)
    if changed:
      m["content"] = new_parts
  return stripped


def response_input(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """Converts Chat Completions messages into Responses API input items."""
  items = []
  for m in messages:
    if m["role"] == "tool":
      items.append({
          "type": "function_call_output",
          "call_id": m["tool_call_id"],
          "output": m["content"],
      })
    elif m["role"] != "assistant":
      content = m["content"]
      if isinstance(content, list):
        converted = []
        for part in content:
          if isinstance(part, dict) and part.get("type") == "text":
            converted.append({"type": "input_text", "text": part.get("text", "")})
          elif isinstance(part, dict) and part.get("type") == "image_url":
            url = (part.get("image_url") or {}).get("url", "")
            converted.append({"type": "input_image", "image_url": url})
        items.append({"role": m["role"], "content": converted})
      else:
        items.append({"role": m["role"], "content": content})
    elif "output_items" in m:
      calls = iter(m.get("tool_calls") or [])
      for item in m["output_items"]:
        call = None
        if item.get("type") == "function_call":
          call = next(calls, None)
        if call:
          item = {
              **item,
              "call_id": call["id"],
              "name": call["function"]["name"],
              "arguments": call["function"]["arguments"],
          }
        items.append(item)
    else:
      if m.get("content"):
        items.append({"role": "assistant", "content": m["content"]})
      items += [
          {
              "type": "function_call",
              "call_id": c["id"],
              "name": c["function"]["name"],
              "arguments": c["function"]["arguments"],
          }
          for c in m.get("tool_calls") or []
      ]
  return items


def chat_usage(usage: Any) -> Any:
  if usage is None:
    return None
  details = getattr(usage, "input_tokens_details", None)
  return types.SimpleNamespace(
      prompt_tokens=usage.input_tokens or 0,
      completion_tokens=usage.output_tokens or 0,
      prompt_tokens_details=types.SimpleNamespace(
          cached_tokens=getattr(details, "cached_tokens", 0) or 0
      ),
  )


class MCPServer(taskbridge.MCPClient):
  """Client wrapper for a single task MCP server and its discovered tools."""

  def __init__(self, session: taskbridge.Session, spec: dict[str, Any]):
    super().__init__(session, spec["url"], client="ple-eng-harness")
    self.name = spec["name"]
    self.tools: list[dict[str, Any]] = []

  async def start(self) -> None:
    await self.initialize()
    self.tools = await self.list_tools()

  async def call(self, name: str, arguments: dict[str, Any]) -> str:
    result = await self.call_tool(name, arguments)
    parts = []
    content = (
        result.get("content") if isinstance(result.get("content"), list) else []
    )
    for item in content:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind == "resource":
        parts.append(json.dumps(item.get("resource"))[:TOOL_RESULT_CHARS])
      elif kind == "resource_link":
        parts.append(json.dumps(item)[:TOOL_RESULT_CHARS])
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or "(no content)"
    return f"error: {text}" if result.get("isError") else text


class MCPRegistry:
  """Connects to task MCP servers once per session and shares them across phases."""

  def __init__(self, session: taskbridge.Session):
    self.session = session
    self.mcp: dict[str, tuple[MCPServer, dict[str, Any]]] = {}
    self.direct_functions: list[dict[str, Any]] = []
    self.use_catalog = False
    self.prompt_section = ""

  async def connect(self, base_tool_count: int) -> None:
    for spec in self.session.mcp_servers:
      server = MCPServer(self.session, spec)
      try:
        await server.start()
      except (taskbridge.TaskError, RuntimeError, ValueError) as exc:
        await self.session.log(f"MCP server {server.name} unavailable: {exc}")
        continue
      for t in server.tools:
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{server.name}__{t['name']}")
        self.mcp[unique_name(name, self.mcp)] = (server, t)
      await self.session.log(
          f"MCP server {server.name}: {len(server.tools)} tools"
      )
    if not self.mcp:
      return
    functions = [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": (t.get("description") or t["name"])[:1024],
                "parameters": (
                    {
                        k: v
                        for k, v in (t.get("inputSchema") or {}).items()
                        if k != "$schema"
                    }
                    or {"type": "object", "properties": {}}
                ),
            },
        }
        for name, (_, t) in self.mcp.items()
    ]
    if (
        len(json.dumps(functions)) <= DIRECT_MCP_CHARS
        and base_tool_count + len(functions) <= MAX_TOOLS
    ):
      self.direct_functions = functions
      self.prompt_section = prompts.MCP_DIRECT
    else:
      self.use_catalog = True
      servers: dict[str, list[str]] = {}
      for name, (server, _) in self.mcp.items():
        servers.setdefault(server.name, []).append(name)
      self.prompt_section = prompts.MCP_CATALOG.format(
          catalog="\n".join(
              f"{s}: {', '.join(names)}" for s, names in servers.items()
          )
      )

  def extra_tools(self) -> list[dict[str, Any]]:
    if not self.mcp:
      return []
    return list(MCP_CATALOG_TOOLS) if self.use_catalog else list(self.direct_functions)

  def find_mcp(self, query: str) -> str:
    words = [w for w in re.split(r"[^a-z0-9]+", query.lower()) if w]

    def score(item: tuple[str, tuple[MCPServer, dict[str, Any]]]) -> int:
      name, (_, t) = item
      text = f"{name} {t.get('description') or ''}".lower()
      return (
          (query == name) * 100
          + sum(w in name.lower() for w in words) * 3
          + sum(w in text for w in words)
      )

    best = [
        item
        for item in sorted(self.mcp.items(), key=score, reverse=True)[:8]
        if score(item) > 0
    ]
    if not best:
      return (
          f"no tool matches {query!r}; the names are listed in the system prompt"
      )
    found = [
        f"{name}: {(t.get('description') or '')[:400]}\nparameters:"
        f" {json.dumps(t.get('inputSchema') or {})}"
        for name, (_, t) in best
    ]
    while len(found) > 1 and len("\n\n".join(found)) > TOOL_RESULT_CHARS:
      found.pop()
    return "\n\n".join(found)


class Reply:
  """Accumulates a streamed chat-completion response and its tool calls."""

  def __init__(self):
    self.text, self.reasoning, self.calls, self.usage, self.finish = (
        "",
        "",
        {},
        None,
        None,
    )
    self.extra: dict[str, Any] = {}
    self._by_index: dict[Any, int] = {}
    self._by_id: dict[str, int] = {}
    self._last: int | None = None

  def add_call(self, part: Any) -> None:
    index, call_id = (
        getattr(part, "index", None),
        getattr(part, "id", None) or "",
    )
    function = getattr(part, "function", None)
    name = (getattr(function, "name", None) or "") if function else ""
    key = self._by_index.get(index) if index is not None else None
    if (
        key is not None
        and call_id
        and self.calls[key]["id"] not in ("", call_id)
    ):
      key = None
    if (
        key is not None
        and not call_id
        and name
        and self._another_call(self.calls[key], name)
    ):
      key = None
    if key is None and call_id:
      key = self._by_id.get(call_id)
    if (
        key is None
        and index is None
        and not call_id
        and self._last is not None
        and not (name and self._another_call(self.calls[self._last], name))
    ):
      key = self._last
    if key is None:
      key = len(self.calls)
      self.calls[key] = {
          "id": "",
          "name": "",
          "arguments": "",
          "extra": {},
          "function_extra": {},
      }
    if index is not None:
      self._by_index[index] = key
    if call_id:
      self._by_id[call_id] = key
    call = self.calls[key]
    call["id"] = call["id"] or call_id
    call["name"] = call["name"] or name
    call["arguments"] += (
        (getattr(function, "arguments", None) or "") if function else ""
    )
    call["extra"] = merged(call["extra"], extra_fields(part, CALL_FIELDS))
    if function:
      call["function_extra"] = merged(
          call["function_extra"], extra_fields(function, FUNCTION_FIELDS)
      )
    self._last = key

  @staticmethod
  def _another_call(call: dict[str, Any], name: str) -> bool:
    if not call["name"]:
      return False
    if name != call["name"]:
      return True
    try:
      return isinstance(json.loads(call["arguments"]), dict)
    except ValueError:
      return False

  def message(self) -> dict[str, Any]:
    message: dict[str, Any] = {
        **self.extra,
        "role": "assistant",
        "content": self.text or None,
    }
    if self.calls:
      message["tool_calls"] = [
          {
              **c["extra"],
              "id": c["id"],
              "type": "function",
              "function": {
                  **c["function_extra"],
                  "name": c["name"],
                  "arguments": c["arguments"],
              },
          }
          for c in self.calls.values()
      ]
    if self.reasoning:
      message["reasoning_content"] = self.reasoning
    return drop_thinking(message, unless=signed)


class OutOfTime(Exception):
  pass


class CutOff(asyncio.TimeoutError):
  pass


class StreamBadRequest(openai.OpenAIError):
  pass


class StreamCut(openai.OpenAIError):
  pass


def stream_error(error: Any) -> openai.OpenAIError:
  def field(name: str) -> Any:
    return error.get(name) if isinstance(error, dict) else getattr(error, name, None)

  message = str(field("message") or "")
  named = {field("type"), field("code")} & BAD_REQUEST
  if named or CONTEXT_FULL.search(message):
    return StreamBadRequest(message)
  return StreamCut(f"the stream reported an error: {message}")


def _guess_mime(path: str, data: bytes) -> str | None:
  if data.startswith(b"\x89PNG\r\n\x1a\n"):
    return "image/png"
  if data.startswith(b"\xff\xd8\xff"):
    return "image/jpeg"
  if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
    return "image/webp"
  ext = posixpath.splitext(path.lower())[1]
  return {
      ".png": "image/png",
      ".jpg": "image/jpeg",
      ".jpeg": "image/jpeg",
      ".webp": "image/webp",
  }.get(ext)


class PhaseAgent:
  """Reusable tool-calling loop with streaming, MCP, compaction, and telemetry."""

  def __init__(
      self,
      session: taskbridge.Session,
      registry: MCPRegistry,
      phase: str,
      system_prompt: str,
      *,
      read_only: bool = False,
      allow_image_read: bool = False,
      record_final: bool = False,
  ):
    self.session = session
    self.registry = registry
    self.phase = phase
    self.read_only = read_only
    self.allow_image_read = allow_image_read
    self.record_final = record_final
    self.vision_disabled = False
    self.pending_images: list[tuple[str, str]] = []

    base_tools = [BASH_TOOL, READ_TOOL]
    if not read_only:
      base_tools += [WRITE_TOOL, EDIT_TOOL]
    if allow_image_read:
      base_tools.append(IMAGE_TOOL)
    self.tools = base_tools + registry.extra_tools()

    self.messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt}
    ]
    self.prompt_tokens = 0
    self.output_ceiling = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
    self.context_window: int | None = None
    self.max_output = self.output_ceiling
    self.token_limit = "max_completion_tokens"
    self.base_effort = {"reasoning_effort": EFFORT}
    self.effort = dict(self.base_effort)
    self.responses = MODEL.lower().startswith(RESPONSES_MODELS)
    self.finish_margin = FINISH_MARGIN_SEC

    # Phase telemetry counters for writeup plots & cost analysis.
    self.turns = 0
    self.total_prompt_tokens = 0
    self.total_completion_tokens = 0
    self.total_cached_tokens = 0
    self.compactions = 0
    self.tool_counts: Counter[str] = Counter()

  async def run_prompt(
      self,
      user_prompt: str,
      step_reserve_sec: float,
      max_turns: int | None = None,
      subphase: str | None = None,
  ) -> str:
    """Appends `user_prompt` and runs until completion, turn cap, or deadline."""
    t0 = time.monotonic()
    start_turns = self.turns
    start_prompt = self.total_prompt_tokens
    start_comp = self.total_completion_tokens
    start_cached = self.total_cached_tokens
    start_compactions = self.compactions
    start_tools = Counter(self.tool_counts)
    phase_label = subphase or self.phase

    self.messages.append({"role": "user", "content": user_prompt})
    left = self.session.time_left()
    self.finish_margin = (
        FINISH_MARGIN_SEC
        if left is None
        else min(FINISH_MARGIN_SEC, max(left, 0) / 4)
    )
    effective_reserve = max(self.finish_margin, step_reserve_sec)

    nudges, head = 0, ""
    answer = ""
    while True:
      call_turns = self.turns - start_turns
      if max_turns is not None and call_turns >= max_turns:
        answer = await self.finish(
            f"Turn budget ({max_turns} turns) reached for phase '{phase_label}'.",
            reserve=max(0.0, effective_reserve - min(180.0, effective_reserve)),
        )
        break
      left = self.session.time_left()
      if left is not None and left < effective_reserve:
        answer = await self.finish(
            f"Time budget reached for phase '{phase_label}'.",
            reserve=max(0.0, effective_reserve - min(180.0, effective_reserve)),
        )
        break
      try:
        reply = await self.complete(reserve=effective_reserve, head=head)
      except OutOfTime:
        answer = await self.finish(
            f"Time budget reached for phase '{phase_label}' while retrying.",
            reserve=0.0,
        )
        break
      except CutOff:
        answer = await self.finish(
            f"Time budget reached for phase '{phase_label}'.",
            reserve=max(0.0, effective_reserve - min(180.0, effective_reserve)),
        )
        break

      self.turns += 1
      arguments = [parse_arguments(call) for call in reply.calls.values()]
      if reply.text or reply.calls:
        self.messages.append(reply.message())
      text = visible(head + reply.text)
      if self.record_final and text:
        self.session.final_message = text

      if not reply.calls:
        if CONTROL_TOKEN_LEAK.search(reply.text or "") and nudges < 4:
          # Open-weight models (e.g. gpt-oss-120b) occasionally leak raw
          # harmony/chat-template tokens as plain text instead of tool_calls.
          # Drop the corrupted assistant turn and nudge for a real tool call.
          if self.messages and self.messages[-1].get("role") == "assistant":
            self.messages.pop()
          nudges += 1
          await self.session.log(
              f"[{phase_label}] control-token leakage detected (nudge {nudges});"
              " retrying for valid tool call"
          )
          self.messages.append({
              "role": "user",
              "content": (
                  "Your previous reply leaked raw control tokens (such as"
                  " <|channel|> or <|message|>) instead of calling a tool."
                  " Do not print control tags. Use the structured function-calling"
                  " tools (bash, read_file, write_file, edit_file, or MCP tools)"
                  " directly and continue executing the task."
              ),
          })
          continue
        if visible(reply.text) and reply.finish == "length":
          nudges, head = 0, head + reply.text
          self.messages.append({
              "role": "user",
              "content": (
                  f"Your reply was cut off at the {self.max_output}-token"
                  " output limit. Continue where it stopped, and put long"
                  " content in files with write_file rather than in a reply."
              ),
          })
          continue
        if visible(reply.text) or nudges >= 3:
          answer = text or (self.session.final_message if self.record_final else "")
          break
        nudges += 1
        if reply.finish == "length":
          # Model spent all output tokens on hidden reasoning without emitting
          # text or a tool call. Strip any images and step down reasoning effort
          # temporarily so the next turn produces a concrete tool call/answer.
          strip_images_from_messages(self.messages)
          if self.effort:
            self.effort = (
                {"reasoning_effort": "medium"}
                if nudges == 1
                else {"reasoning_effort": "low"}
            )
          await self.session.log(
              f"[{phase_label}] silent-reasoning cap hit (nudge {nudges}); "
              f"stepping reasoning_effort -> {self.effort.get('reasoning_effort', 'none')}"
          )
          self.messages.append({
              "role": "user",
              "content": (
                  "Your hidden reasoning hit the output token limit before"
                  " producing a tool call or visible answer. Keep your thinking"
                  " brief and immediately make ONE concrete tool call or write"
                  " your deliverable now."
              ),
          })
        else:
          self.messages.append({
              "role": "user",
              "content": (
                  "Continue the task; when this phase is complete, reply with"
                  " your final answer."
              ),
          })
        continue

      nudges, head = 0, ""
      if self.effort != self.base_effort:
        self.effort = dict(self.base_effort)
      self.pending_images.clear()
      for call, args in zip(reply.calls.values(), arguments):
        self.tool_counts[call["name"]] += 1
        result = (
            await self.run_tool(call["name"], args, effective_reserve)
            if isinstance(args, dict)
            else args
        )
        if reply.finish == "length" and isinstance(args, str):
          result += (
              f" Your reply hit the {self.max_output}-token output limit; write"
              " large files in parts."
          )
        self.messages.append(
            {"role": "tool", "tool_call_id": call["id"], "content": result}
        )

      if self.pending_images and not self.vision_disabled:
        blocks: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": "Visual inspection images requested by inspect_image:",
            }
        ]
        for img_path, data_url in self.pending_images:
          blocks.append({"type": "text", "text": f"Image: {img_path}"})
          blocks.append({"type": "image_url", "image_url": {"url": data_url}})
        self.messages.append({"role": "user", "content": blocks})
        self.pending_images.clear()

      left = self.session.time_left()
      note_parts = []
      if max_turns is not None:
        turns_left = max(0, max_turns - (self.turns - start_turns))
        note_parts.append(f"{turns_left} turns left in {phase_label}")
      if left is not None:
        step_left_min = max(0, int((left - effective_reserve) // 60))
        total_left_min = max(0, int(left // 60))
        note_parts.append(f"{step_left_min} min left in {phase_label}; {total_left_min} min total")
      if note_parts:
        self.messages[-1]["content"] = self._append_note(
            self.messages[-1]["content"],
            f"\n[{', '.join(note_parts)}]",
        )
      if self.prompt_tokens > self.compact_at():
        await self.compact()

    delta_tools = {
        k: v - start_tools[k]
        for k, v in self.tool_counts.items()
        if v - start_tools[k] > 0
    }
    await self.emit_telemetry(
        time.monotonic() - t0,
        phase_override=phase_label,
        extra={
            "turns": self.turns - start_turns,
            "prompt_tokens": self.total_prompt_tokens - start_prompt,
            "completion_tokens": self.total_completion_tokens - start_comp,
            "cached_tokens": self.total_cached_tokens - start_cached,
            "compactions": self.compactions - start_compactions,
            "tools": delta_tools,
        },
    )
    return answer

  @staticmethod
  def _append_note(content: Any, note: str) -> Any:
    if isinstance(content, str):
      return content + note
    if isinstance(content, list):
      return content + [{"type": "text", "text": note}]
    return content

  async def emit_telemetry(
      self,
      elapsed_sec: float,
      phase_override: str | None = None,
      extra: dict[str, Any] | None = None,
  ) -> None:
    payload = {
        "phase": phase_override or self.phase,
        "model": MODEL,
        "turns": self.turns,
        "prompt_tokens": self.total_prompt_tokens,
        "completion_tokens": self.total_completion_tokens,
        "cached_tokens": self.total_cached_tokens,
        "compactions": self.compactions,
        "elapsed_sec": round(elapsed_sec, 1),
        "tools": dict(self.tool_counts),
        **(extra or {}),
    }
    await self.session.log(f"[TELEMETRY] {json.dumps(payload, sort_keys=True)}")

  async def finish(self, why: str, reserve: float = 0.0) -> str:
    self.messages.append({
        "role": "user",
        "content": (
            f"{why} Stop calling tools now and reply with your concise final"
            " answer for this phase."
        ),
    })
    left = self.session.time_left()
    wrap_reserve = (
        0.0
        if left is None
        else max(reserve, left - max(5, taskbridge.time_share(left, 30)))
    )
    try:
      text = visible(
          (
              await self.complete(tool_choice="none", reserve=wrap_reserve, head="")
          ).text
      )
    except (CutOff, openai.OpenAIError, OutOfTime):
      text = ""
    if self.record_final and text:
      self.session.final_message = text
    return text or (self.session.final_message if self.record_final else "")

  async def complete(
      self,
      tool_choice: str = "auto",
      reserve: float | None = None,
      head: str | None = None,
  ) -> Reply:
    reserve = self.finish_margin if reserve is None else reserve
    waits = iter(RETRY_WAITS)
    while True:
      try:
        reply = await self.stream(self.messages, tool_choice, reserve, head)
        if reply.finish is None:
          raise StreamCut("the stream ended without a finish reason")
        await self.record(reply)
        return reply
      except openai.APIStatusError as exc:
        if exc.status_code == 400 and await self.remedy(str(exc)):
          continue
        if not (exc.status_code in (408, 409, 429) or exc.status_code >= 500):
          raise
        failure = exc
      except StreamBadRequest as exc:
        if await self.remedy(str(exc)):
          continue
        raise
      except (openai.APIError, StreamCut) as exc:
        failure = exc
      wait = next(waits, None)
      if wait is None:
        raise failure
      left = self.session.time_left()
      if left is not None and left - wait < reserve:
        await self.session.log(
            f"model call failed ({str(failure)[:300]}); no time left to wait {wait}s"
        )
        raise OutOfTime(str(failure)[:300]) from failure
      await self.session.log(
          f"model call failed ({str(failure)[:300]}); again in {wait}s"
      )
      await asyncio.sleep(wait)

  async def remedy(self, error: str) -> bool:
    if CONTEXT_FULL.search(error):
      if strip_images_from_messages(self.messages):
        await self.session.log("context full: stripped images from history")
        self.prompt_tokens = self.estimate_prompt_tokens()
        return True
      sent, measured = self.max_output, self.learn_context(error)
      if measured and self.room() >= MIN_OUTPUT and self.output_limit() < sent:
        return True
      return bool(
          await self.compact(force=True)
          or (not measured and self.output_limit() < sent)
          or self.cut_unread()
      )
    if not self.vision_disabled and VISION_UNSUPPORTED.search(error):
      if strip_images_from_messages(self.messages):
        self.vision_disabled = True
        await self.session.log("endpoint rejected image input; disabling inspect_image")
        return True
    return (
        self.use_responses(error)
        or self.use_max_tokens(error)
        or self.drop_effort(error)
        or self.shrink_output(error)
    )

  def use_responses(self, error: str) -> bool:
    if self.responses or not RESPONSES_ONLY.search(error):
      return False
    self.responses = True
    return True

  def use_max_tokens(self, error: str) -> bool:
    if (
        self.token_limit != "max_completion_tokens"
        or "max_completion_tokens" not in error
        or not UNSUPPORTED.search(error)
    ):
      return False
    self.token_limit = "max_tokens"
    return True

  def drop_effort(self, error: str) -> bool:
    if not self.effort or not re.search(r"reasoning[._]effort", error):
      return False
    self.effort = {}
    self.base_effort = {}
    return True

  def shrink_output(self, error: str) -> bool:
    if UNSUPPORTED.search(error):
      return False
    limit = re.search(r"(\d+)\s*\(exclusive\)", error)
    stated = re.search(
        r"at most (\d+)|(\d+), which is the maximum|maximum (?:allowed"
        r" )?(?:number of )?(?:output|completion) tokens (?:is |of )?(\d+)",
        error,
        re.I,
    )
    if limit:
      new = int(limit.group(1)) - 1
    elif stated:
      new = int(next(g for g in stated.groups() if g))
    elif re.search(
        r"max_?(completion_)?tokens|maxOutputTokens|output tokens", error, re.I
    ):
      new = self.max_output // 2
    else:
      return False
    if new >= self.max_output or new < MIN_OUTPUT:
      return False
    self.output_ceiling = new
    return True

  def learn_context(self, error: str) -> bool:
    window, prompt = WINDOW_RE.search(error), PROMPT_RE.search(error)
    if window:
      self.context_window = int(next(g for g in window.groups() if g))
    if prompt:
      self.prompt_tokens = int(next(g for g in prompt.groups() if g))
    return bool(prompt and self.context_window)

  def room(self) -> int | None:
    return (
        self.context_window - self.prompt_tokens - CONTEXT_MARGIN
        if self.context_window
        else None
    )

  def output_limit(self) -> int:
    room = self.room()
    return (
        self.output_ceiling
        if room is None
        else max(MIN_OUTPUT, min(self.output_ceiling, room))
    )

  def compact_at(self) -> int:
    if not self.context_window:
      return COMPACT_AT_TOKENS
    room = min(self.output_ceiling, self.context_window // 2)
    return max(
        self.context_window // 4,
        min(COMPACT_AT_TOKENS, self.context_window - room - CONTEXT_MARGIN),
    )

  def estimate_prompt_tokens(self) -> int:
    return (
        sum(
            len(json.dumps({k: v for k, v in m.items() if k != "output_items"}))
            for m in self.messages
        )
        // 4
    )

  async def stream(
      self,
      messages: list[dict[str, Any]],
      tool_choice: str,
      reserve: float,
      head: str | None = None,
  ) -> Reply:
    left = self.session.time_left()
    self.max_output = self.output_limit()
    reply = Reply()

    async def read() -> None:
      if self.responses:
        await self.respond(reply, messages, tool_choice)
        return
      stream = await client.chat.completions.create(
          model=MODEL,
          messages=marked(messages),
          tools=self.tools,
          tool_choice=tool_choice,
          stream=True,
          stream_options={"include_usage": True},
          **self.effort,
          **{self.token_limit: self.max_output},
      )
      async for chunk in stream:
        reply.usage = chunk.usage or reply.usage
        if not chunk.choices:
          continue
        delta = chunk.choices[0].delta
        reply.finish = chunk.choices[0].finish_reason or reply.finish
        reply.text += delta.content or ""
        reply.reasoning += (
            getattr(delta, "reasoning_content", None)
            or getattr(delta, "reasoning", None)
            or ""
        )
        reply.extra = merged(reply.extra, extra_fields(delta, DELTA_FIELDS))
        for part in delta.tool_calls or []:
          reply.add_call(part)

    timeout = None if left is None else max(1.0, left - reserve)
    try:
      await asyncio.wait_for(read(), timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError) as exc:
      if self.record_final and head is not None:
        self.session.final_message = (
            visible(head + reply.text) or self.session.final_message
        )
      if isinstance(exc, asyncio.CancelledError):
        raise
      raise CutOff() from None
    except openai.APIError as exc:
      said = {
          "message": getattr(exc, "message", None) or str(exc),
          "type": getattr(exc, "type", None),
          "code": getattr(exc, "code", None),
      }
      if isinstance(exc, openai.APIStatusError) or isinstance(
          stream_error(said), StreamCut
      ):
        raise
      raise StreamBadRequest(said["message"]) from exc
    for n, call in reply.calls.items():
      call["id"] = call["id"] or f"call_{n}_{len(self.messages)}"
      call["name"] = call["name"].split("<|")[0].strip()
    return reply

  async def respond(
      self, reply: Reply, messages: list[dict[str, Any]], tool_choice: str
  ) -> None:
    effort = self.effort.get("reasoning_effort")
    stream = await client.responses.create(
        model=MODEL,
        input=response_input(messages),
        tools=[
            {"type": "function", **t["function"], "strict": False}
            for t in self.tools
        ],
        tool_choice=tool_choice,
        stream=True,
        store=False,
        include=["reasoning.encrypted_content"],
        max_output_tokens=self.max_output,
        **({"reasoning": {"effort": effort}} if effort else {}),
    )
    async for event in stream:
      kind = getattr(event, "type", "")
      if kind == "response.output_text.delta":
        reply.text += event.delta or ""
      elif kind in ("error", "response.failed"):
        raise stream_error(
            getattr(getattr(event, "response", None), "error", None) or event
        )
      elif kind in ("response.completed", "response.incomplete"):
        done = event.response
        items = [i.model_dump(exclude_none=True) for i in done.output or []]
        reply.extra = {"output_items": items}
        reply.text = "".join(
            part.get("text", "")
            for item in items
            if item.get("type") == "message"
            for part in item.get("content") or []
            if part.get("type") == "output_text"
        )
        for item in items:
          if item.get("type") == "function_call":
            reply.calls[len(reply.calls)] = {
                "id": item.get("call_id") or "",
                "name": item.get("name") or "",
                "arguments": item.get("arguments") or "",
                "extra": {},
                "function_extra": {},
            }
        reply.usage = chat_usage(done.usage)
        reason = getattr(done.incomplete_details, "reason", None)
        if kind == "response.completed":
          reply.finish = "tool_calls" if reply.calls else "stop"
        else:
          reply.finish = reason if reason == "content_filter" else "length"

  async def record(self, reply: Reply) -> None:
    if reply.usage is None:
      self.prompt_tokens = self.estimate_prompt_tokens()
      return
    self.prompt_tokens = reply.usage.prompt_tokens or 0
    await self.report(reply)

  async def report(self, reply: Reply) -> None:
    usage = reply.usage
    if usage is None:
      return
    cached = (
        getattr(
            getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0
        )
        or 0
    )
    prompt_toks = usage.prompt_tokens or 0
    comp_toks = usage.completion_tokens or 0
    self.total_prompt_tokens += prompt_toks
    self.total_completion_tokens += comp_toks
    self.total_cached_tokens += cached
    await self.session.usage(MODEL, prompt_toks, comp_toks, cached)

  async def run_tool(
      self, name: str, args: dict[str, Any], step_reserve: float
  ) -> str:
    await self.session.log(f"[{self.phase}] {name} {json.dumps(args)[:400]}")
    try:
      if name == "mcp_call":
        name, args = str(args.get("tool", "")), args.get("arguments") or {}
        args = json.loads(args) if isinstance(args, str) else args
        if name not in self.registry.mcp:
          return f"error: no tool named {name!r}; use mcp_find"
      if name in self.registry.mcp:
        server, t = self.registry.mcp[name]
        return clip(await server.call(t["name"], args))
      if name == "mcp_find":
        return self.registry.find_mcp(str(args.get("query", "")))
      if name == "bash":
        return clip(
            await self.bash(
                args["command"],
                args.get("timeout_sec", 120),
                step_reserve=step_reserve,
            )
        )
      if name == "read_file":
        return clip(await self.read_file(args["path"]))
      if name == "inspect_image":
        if not self.allow_image_read:
          return "error: inspect_image is disabled"
        return await self.inspect_image(args["path"])
      if name == "write_file":
        if self.read_only:
          return f"error: phase '{self.phase}' is read-only; do not write files"
        return clip(
            await self.write_file(
                args["path"], args["content"], args.get("append", False)
            )
        )
      if name == "edit_file":
        if self.read_only:
          return f"error: phase '{self.phase}' is read-only; do not edit files"
        return clip(
            await self.edit_file(
                args["path"],
                args["old_text"],
                args["new_text"],
                args.get("replace_all", False),
            )
        )
      return f"error: there is no tool named {name}"
    except taskbridge.TaskError as exc:
      return f"error: {exc}"
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
    ) as exc:
      return f"error: {type(exc).__name__}: {exc}"

  def path(self, path: str) -> str:
    return (
        path
        if path.startswith("/")
        else posixpath.join(self.session.workdir, path)
    )

  async def bash(
      self, command: str, timeout_sec: int = 120, step_reserve: float = 180
  ) -> str:
    cap = int(self.session.limits.get("exec_timeout_sec") or 600)
    left = self.session.time_left()
    if left is not None:
      cap = min(cap, max(1, int(left - step_reserve)))
    result = await self.session.exec(
        command, taskbridge.positive_int(timeout_sec, 120, cap)
    )
    note = " (timed out)" if result.get("timed_out") else ""
    return (
        f"exit code {result['exit_code']}{note}\n"
        f"{result['output'] or '(no output)'}"
    )

  async def read_file(self, path: str) -> str:
    data = await self.session.read_file(self.path(path))
    if b"\0" in data[:8192]:
      return (
          f"{path} is a binary file ({len(data)} bytes); inspect it with bash"
          " (python3, unzip -l, pdftoppm, ...) or inspect_image for PNG/JPEG"
      )
    return data.decode("utf-8", "replace") or "(empty file)"

  async def inspect_image(self, path: str) -> str:
    if self.vision_disabled:
      return "error: this model endpoint does not support image inspection; use bash/python instead"
    resolved = self.path(path)
    data = await self.session.read_file(resolved)
    if not data:
      return f"error: {resolved} is empty"
    if len(data) > MAX_IMAGE_BYTES:
      return (
          f"error: {resolved} is {len(data)} bytes (limit {MAX_IMAGE_BYTES});"
          " downscale it to <= 4 MB with python3/PIL or convert to JPEG first"
      )
    mime = _guess_mime(resolved, data)
    if not mime:
      return (
          f"error: {resolved} is not a PNG/JPEG/WEBP image; render PDF/CAD"
          " pages to PNG first"
      )
    b64 = base64.b64encode(data).decode("ascii")
    self.pending_images.append((resolved, f"data:{mime};base64,{b64}"))
    return f"loaded {resolved} ({mime}, {len(data)} bytes); attached in the next user message"

  async def write_file(
      self, path: str, content: str, append: bool = False
  ) -> str:
    size = await self.session.write_file(
        self.path(path), content, append=bool(append)
    )
    return f"{path} now holds {size} bytes"

  async def edit_file(
      self, path: str, old_text: str, new_text: str, replace_all: bool = False
  ) -> str:
    text = (await self.session.read_file(self.path(path))).decode("utf-8")
    count = text.count(old_text) if old_text else 0
    if count == 0:
      return f"error: old_text was not found in {path}"
    if count > 1 and not replace_all:
      return (
          f"error: old_text occurs {count} times in {path}; add context to make"
          " it unique, or set replace_all"
      )
    await self.session.write_file(
        self.path(path),
        text.replace(old_text, new_text, -1 if replace_all else 1),
    )
    return f"replaced {count if replace_all else 1} occurrence(s) in {path}"

  def unread(self) -> list[dict[str, Any]]:
    last = max(
        (n for n, m in enumerate(self.messages) if m["role"] == "assistant"),
        default=0,
    )
    return [m for m in self.messages[last:] if m["role"] == "tool"]

  async def compact(self, force: bool = False) -> bool:
    self.compactions += 1
    # Always drop older inline base64 images first so context stays lean.
    if len(self.messages) > 6:
      strip_images_from_messages(self.messages[:-4])
    unread = {id(m) for m in self.unread()}
    results = [
        (n, m) for n, m in enumerate(self.messages) if m["role"] == "tool"
    ]
    cuts, size = [], max(
        self.estimate_prompt_tokens(), self.prompt_tokens if force else 0
    )
    for n, m in results if force else results[:-KEEP_RECENT_RESULTS]:
      if force and self.context_window and size <= self.compact_at():
        break
      if isinstance(m["content"], str) and len(m["content"]) > 600 and id(m) not in unread:
        size -= (len(m["content"]) - 400) // 4
        m["content"] = (
            m["content"][:400]
            + "\n[... removed to save context; run the tool again if needed ...]"
        )
        cuts.append(n)
    if cuts:
      await self.session.log(f"[{self.phase}] context: cut {len(cuts)} old tool results")
      self.prompt_tokens = self.estimate_prompt_tokens()
      if not force or not self.context_window or self.prompt_tokens <= self.compact_at():
        return True
    cut = len(self.messages) - 6
    while cut > 3 and self.messages[cut]["role"] == "tool":
      cut -= 1
    if cut < 10:
      return bool(cuts)
    try:
      notes = await self.stream(
          self.messages[:cut]
          + [{"role": "user", "content": prompts.SUMMARY_PROMPT}],
          "none",
          self.finish_margin,
      )
    except (openai.APIError, StreamCut, asyncio.TimeoutError) as exc:
      await self.session.log(
          f"[{self.phase}] context: notes failed ({str(exc)[:200] or 'out of time'})"
      )
      return bool(cuts)
    await self.report(notes)
    if notes.finish is None:
      return bool(cuts)
    text = visible(notes.text)
    if not text:
      return bool(cuts)
    if notes.finish == "length":
      text += "\n[the notes were cut off at the output limit]"
    self.messages = (
        self.messages[:2]
        + [{
            "role": "user",
            "content": (
                "Your notes on the work so far (earlier turns were removed"
                " to save context):\n"
                + text
            ),
        }]
        + self.messages[cut:]
    )
    await self.session.log(
        f"[{self.phase}] context: replaced {cut - 2} messages with notes"
    )
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True

  def cut_unread(self) -> bool:
    unread = [
        m for m in self.unread()
        if isinstance(m["content"], str) and len(m["content"]) > 2 * UNREAD_KEEP
    ]
    if not unread:
      return False
    share = None
    if self.context_window:
      rest = (
          self.estimate_prompt_tokens()
          - sum(len(m["content"]) for m in unread) // 4
      )
      share = (self.compact_at() - rest) * 4 // len(unread)
    for m in unread:
      size = len(m["content"])
      keep = size // 2 if share is None or share >= size - 100 else share
      m["content"] = clip(m["content"], max(UNREAD_KEEP, keep))
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True


def _is_pass(verdict: str) -> bool:
  """True only for an explicit PASS token; empty/blank verdicts are not a pass."""
  if not verdict:
    return False
  cleaned = verdict.strip("*_`#. \r\n\t").upper()
  return cleaned == "PASS"


async def solve(session: taskbridge.Session) -> str:
  """Orchestrates v4 Warm-Cache Single-Context (+ optional Planner/Verifier ablations)."""
  total_sec = session.time_left()
  use_multi_phase = total_sec is None or total_sec >= MIN_MULTI_PHASE_SEC
  run_planner = ENABLE_PLANNER and use_multi_phase
  run_verifier = ENABLE_VERIFIER and use_multi_phase and MAX_VERIFY_ROUNDS > 0
  run_warm_gate = ENABLE_WARM_GATE and use_multi_phase and WARM_GATE_MAX_PASSES > 0

  print(
      f"task: workdir={session.workdir}, model={MODEL}, "
      f"mcp={len(session.mcp_servers)}, planner={run_planner}, "
      f"verifier={run_verifier}, warm_gate={run_warm_gate}, "
      f"eng_prompt={ENABLE_ENGINEERING_PROMPT}, image_read={ENABLE_IMAGE_READ}",
      file=sys.stderr,
  )

  registry = MCPRegistry(session)
  await registry.connect(base_tool_count=5 if ENABLE_IMAGE_READ else 4)

  image_hint = ", and inspect_image (for rendered PNG/JPEG drawings)" if ENABLE_IMAGE_READ else ""
  minutes_str = str(int(total_sec / 60)) if total_sec else "unlimited"

  def reserve_for_share(share: float) -> float:
    return 0.0 if total_sec is None else max(float(FINISH_MARGIN_SEC), total_sec * share)

  def has_time(reserve_sec: float) -> bool:
    left = session.time_left()
    return left is None or (left - reserve_sec) >= MIN_STEP_SEC

  # Phase 1: Bounded Read-Only Intake & Exhaustive File-Coverage Brief.
  plan = ""
  if run_planner:
    planner_sys = prompts.PLANNER_SYSTEM.format(
        workdir=session.workdir,
        mcp=registry.prompt_section,
        image_hint=image_hint,
        max_turns=PLAN_MAX_TURNS,
    )
    planner = PhaseAgent(
        session,
        registry,
        phase="planner",
        system_prompt=planner_sys,
        read_only=True,
        allow_image_read=ENABLE_IMAGE_READ,
        record_final=False,
    )
    plan_reserve = reserve_for_share(1.0 - PLAN_TIME_SHARE)
    if has_time(plan_reserve):
      plan = await planner.run_prompt(
          session.instruction,
          step_reserve_sec=plan_reserve,
          max_turns=PLAN_MAX_TURNS,
      )
      await session.log(f"[planner] plan chars={len(plan)}")

  # Phase 2: Engineering Execution Worker.
  worker_template = (
      prompts.ENGINEERING_WORKER_SYSTEM
      if ENABLE_ENGINEERING_PROMPT
      else prompts.BASELINE_SYSTEM
  )
  worker_sys = worker_template.format(
      workdir=session.workdir,
      mcp=registry.prompt_section,
      minutes=minutes_str,
      image_hint=image_hint,
  )
  worker = PhaseAgent(
      session,
      registry,
      phase="worker",
      system_prompt=worker_sys,
      read_only=False,
      allow_image_read=ENABLE_IMAGE_READ,
      record_final=True,
  )
  worker_prompt = (
      f"{session.instruction}\n\n"
      f"## Phase 1 Intake Brief & Exhaustive Constraint Checklist\n"
      f"(Verify against the actual files; correct anything inaccurate.)\n\n"
      f"{plan}"
      if plan
      else session.instruction
  )
  worker_reserve = reserve_for_share(VERIFY_TIME_SHARE) if run_verifier else float(FINISH_MARGIN_SEC)
  summary = await worker.run_prompt(
      worker_prompt,
      step_reserve_sec=worker_reserve,
      subphase="worker_main",
  )

  # v4 Warm-Cache Pre-Exit Engineering QA Gate (runs in the SAME warm prefix-cached context).
  if run_warm_gate:
    for gate_idx in range(1, WARM_GATE_MAX_PASSES + 1):
      if not has_time(float(FINISH_MARGIN_SEC)):
        await session.log(f"[warm_gate] skipping pass {gate_idx}: insufficient time")
        break
      gate_prompt = prompts.WARM_GATE_PROMPT.format(
          gate_pass=gate_idx,
          max_passes=WARM_GATE_MAX_PASSES,
          max_turns=WARM_GATE_MAX_TURNS,
      )
      updated = await worker.run_prompt(
          gate_prompt,
          step_reserve_sec=float(FINISH_MARGIN_SEC),
          max_turns=WARM_GATE_MAX_TURNS,
          subphase=f"warm_gate_r{gate_idx}",
      )
      if updated:
        summary = updated

  # Phase 3: Bounded Independent Consistency & EoR Verifier + Fix Rounds.
  if run_verifier:
    verifier_sys = prompts.VERIFIER_SYSTEM.format(
        workdir=session.workdir,
        mcp=registry.prompt_section,
        image_hint=image_hint,
        max_turns=VERIFY_MAX_TURNS,
    )
    for round_idx in range(1, MAX_VERIFY_ROUNDS + 1):
      verify_reserve = reserve_for_share(VERIFY_TIME_SHARE / (round_idx + 1))
      if not has_time(verify_reserve):
        await session.log(f"[verifier] skipping round {round_idx}: insufficient time")
        break
      verifier = PhaseAgent(
          session,
          registry,
          phase=f"verifier_r{round_idx}",
          system_prompt=verifier_sys,
          read_only=True,
          allow_image_read=ENABLE_IMAGE_READ,
          record_final=False,
      )
      review_prompt = (
          f"## Original Engineering Task\n{session.instruction}\n\n"
          + (f"## Intake Constraint Checklist\n{plan}\n\n" if plan else "")
          + f"## Engineer's Delivery Summary\n{summary}"
      )
      verdict = await verifier.run_prompt(
          review_prompt,
          step_reserve_sec=verify_reserve,
          max_turns=VERIFY_MAX_TURNS,
      )
      passed = _is_pass(verdict)
      await session.log(
          f"[TELEMETRY] {json.dumps({'phase': f'verifier_r{round_idx}_verdict', 'passed': passed, 'chars': len(verdict)})}"
      )
      if passed or not has_time(float(FINISH_MARGIN_SEC)):
        break
      fix_prompt = (
          f"An independent Engineer-of-Record QA reviewer (round {round_idx})"
          " audited your deliverables and found these concrete defects:\n\n"
          f"{verdict}\n\n"
          "Verify each defect directly against the source files and your master"
          " Python model, fix every valid issue, regenerate affected deliverables"
          " from your single-source-of-truth results, re-run your cross-deliverable"
          " consistency audit, and reply with your updated engineering transmittal."
      )
      fix_reserve = (
          reserve_for_share(VERIFY_TIME_SHARE / (round_idx + 2))
          if round_idx < MAX_VERIFY_ROUNDS
          else float(FINISH_MARGIN_SEC)
      )
      updated = await worker.run_prompt(
          fix_prompt,
          step_reserve_sec=fix_reserve,
          subphase=f"worker_fix_r{round_idx}",
      )
      if updated:
        summary = updated

  return summary or session.final_message


if __name__ == "__main__":
  taskbridge.run(solve)
