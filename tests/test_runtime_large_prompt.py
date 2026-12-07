"""A system prompt too large for one argv string must never reach the CLI's argv.

The SDK passes the appended system prompt as a single command-line argument,
and Linux caps one argument at 131,072 bytes. pmm-agent's prompt (its whole
skill inlined, ~225 KB) failed every ask with "[Errno 7] Argument list too
long" (2026-12-06). Above SYSTEM_PROMPT_ARG_LIMIT the runtime now writes the
prompt to a private file and passes --append-system-prompt-file: it stays the
system prompt, with the same authority, and is deleted when the run ends.
"""
import asyncio
import os
import stat

from agent_tools import runtime
from agent_tools.runtime import SYSTEM_PROMPT_ARG_LIMIT, _system_prompt_file

LINUX_MAX_ARG_STRLEN = 131_072


def test_small_prompt_stays_inline():
    assert _system_prompt_file("be brief") is None
    assert _system_prompt_file("x" * SYSTEM_PROMPT_ARG_LIMIT) is None


def test_large_prompt_goes_to_a_private_file():
    big = "skill line\n" * 20_500  # ~225 KB, like pmm-agent
    path = _system_prompt_file(big)
    try:
        assert path is not None
        with open(path, encoding="utf-8") as f:
            assert f.read() == big
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    finally:
        os.remove(path)


def test_limit_counts_bytes_not_characters():
    wide = "€" * 40_000  # 120,000 bytes in 40,000 characters
    path = _system_prompt_file(wide)
    assert path is not None
    os.remove(path)


def test_limit_leaves_headroom_under_the_kernel_cap():
    assert SYSTEM_PROMPT_ARG_LIMIT < LINUX_MAX_ARG_STRLEN - 20_000


def _run(monkeypatch, append):
    seen = {}

    class FakeClient:
        def __init__(self, options):
            seen["system_prompt"] = options.system_prompt
            seen["extra_args"] = dict(options.extra_args)
            path = options.extra_args.get("append-system-prompt-file")
            if path:
                with open(path, encoding="utf-8") as f:
                    seen["file_text"] = f.read()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def query(self, msg):
            seen["query"] = msg

        async def receive_response(self):
            if False:
                yield None

    monkeypatch.setattr(runtime, "ClaudeSDKClient", FakeClient)
    monkeypatch.setattr(runtime, "post_in_thread", lambda *a, **k: {"ts": "1.1"})
    monkeypatch.setattr(runtime, "_emit_cost_telemetry", lambda **k: None)
    asyncio.run(
        runtime.run_ask_async(
            text="what's in your queue?",
            channel_id="C1",
            thread_ts="1.0",
            system_prompt_append=append,
            mcp_servers={},
        )
    )
    return seen


def test_run_ask_passes_a_large_prompt_as_a_file_and_cleans_up(monkeypatch):
    big = "competitor note\n" * 15_000  # 240,000 bytes
    seen = _run(monkeypatch, big)
    assert seen["system_prompt"] == {"type": "preset", "preset": "claude_code"}
    assert seen["file_text"] == big
    assert big not in seen["query"]  # the prompt never moves into the user turn
    assert not os.path.exists(seen["extra_args"]["append-system-prompt-file"])


def test_run_ask_keeps_a_small_prompt_inline(monkeypatch):
    seen = _run(monkeypatch, "be brief")
    assert seen["system_prompt"]["append"] == "be brief"
    assert seen["extra_args"] == {}
