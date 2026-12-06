import asyncio
import json

from agent_tools import runtime
from agent_tools.runtime import _make_pre_tool_use_hook, tool_event_line


def test_line_keeps_only_safe_hints_and_strips_url_queries():
    line = tool_event_line(
        "pmm",
        "WebFetch",
        {"url": "https://www.runpod.io/pricing?token=abc#x", "prompt": "summarize everything", "headers": {"a": "b"}},
        "toolu_1",
        now=1.0,
    )
    assert json.loads(line) == {
        "evt": "tool",
        "agent": "pmm",
        "tool": "WebFetch",
        "input": {"url": "https://www.runpod.io/pricing"},
        "id": "toolu_1",
        "ts": 1.0,
    }
    assert "\n" not in line


def test_long_values_are_clipped_and_non_dict_input_is_ignored():
    assert len(json.loads(tool_event_line("x", "Grep", {"pattern": "a" * 500}))["input"]["pattern"]) == 120
    assert json.loads(tool_event_line("x", "mcp__snowflake__query", "raw"))["input"] == {}


def test_agent_name_falls_back_to_env(monkeypatch):
    monkeypatch.setenv("AGENT_NAME", "ea")
    assert json.loads(tool_event_line(None, "Read", {}))["agent"] == "ea"


def test_hook_prints_one_line_and_never_alters_the_call(capsys, monkeypatch):
    monkeypatch.delenv("AGENT_TOOL_EVENTS", raising=False)
    hook = _make_pre_tool_use_hook("revops")
    out = asyncio.run(hook({"tool_name": "Read", "tool_input": {"file_path": "/app/x.md"}}, "toolu_2", None))
    assert out == {}
    printed = capsys.readouterr().out.strip().splitlines()
    assert len(printed) == 1 and json.loads(printed[0])["tool"] == "Read"


def test_hook_can_be_turned_off(capsys, monkeypatch):
    monkeypatch.setenv("AGENT_TOOL_EVENTS", "0")
    assert asyncio.run(_make_pre_tool_use_hook("revops")({"tool_name": "Read"}, "t", None)) == {}
    assert capsys.readouterr().out == ""


def test_hook_is_registered_with_the_agent_options():
    src = open(runtime.__file__).read()
    assert '"PreToolUse": [HookMatcher(hooks=[_make_pre_tool_use_hook(agent_name)])]' in src
