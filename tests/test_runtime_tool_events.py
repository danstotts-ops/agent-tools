import asyncio
import json

from agent_tools import runtime
from agent_tools.runtime import _make_pre_tool_use_hook, tool_event_line


def test_url_keeps_only_the_hostname():
    for url in (
        "https://user:pass@hooks.slack.com/services/T000/B000/SECRETTOKEN?x=1#frag",
        "https://hooks.slack.com/services/T000/B000/SECRETTOKEN",
    ):
        line = tool_event_line("pmm", "WebFetch", {"url": url, "prompt": "summarize"}, "toolu_1", now=1.0)
        assert json.loads(line) == {"evt": "tool", "agent": "pmm", "tool": "WebFetch", "input": {"host": "hooks.slack.com"}, "id": "toolu_1", "ts": 1.0}
        assert "SECRET" not in line and "pass" not in line and "user" not in line


def test_file_path_keeps_only_the_base_name_and_free_text_is_never_logged():
    line = tool_event_line("x", "Read", {"file_path": "/home/app/customers/acme/brief.md"})
    assert json.loads(line)["input"] == {"file": "brief.md"}
    for inp in ({"query": "acme corp churn risk"}, {"pattern": "password=.*"}, {"command": "cat .env"}):
        assert json.loads(tool_event_line("x", "Grep", inp))["input"] == {}


def test_bad_urls_and_non_dict_input_are_ignored():
    assert json.loads(tool_event_line("x", "WebFetch", {"url": "http://[bad"}))["input"] == {}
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
