"""A system prompt too large for one argv string must never reach the CLI's argv.

The SDK passes the appended system prompt as a single command-line argument,
and Linux caps one argument at 131,072 bytes. pmm-agent's prompt (its whole
skill inlined, ~225 KB) failed every ask with "[Errno 7] Argument list too
long" (2026-12-06). Above SYSTEM_PROMPT_ARG_LIMIT the runtime now sends the
prompt as a brief at the top of the first user message, which goes over stdin.
"""
import asyncio

from agent_tools import runtime
from agent_tools.runtime import (
    SYSTEM_PROMPT_ARG_LIMIT,
    _build_user_msg,
    _split_system_prompt,
)

LINUX_MAX_ARG_STRLEN = 131_072


def test_small_prompt_is_untouched():
    assert _split_system_prompt("be brief") == ("be brief", None)
    edge = "x" * SYSTEM_PROMPT_ARG_LIMIT
    assert _split_system_prompt(edge) == (edge, None)


def test_large_prompt_becomes_a_pointer_and_a_brief():
    big = "skill line\n" * 20_500  # ~225 KB, like pmm-agent
    append, brief = _split_system_prompt(big)
    assert brief == big
    assert "<agent_brief>" in append
    assert len(append.encode("utf-8")) < 2_000


def test_limit_counts_bytes_not_characters():
    # 40,000 three-byte characters is 120,000 bytes: over the limit.
    wide = "€" * 40_000
    assert len(wide) < SYSTEM_PROMPT_ARG_LIMIT
    assert _split_system_prompt(wide)[1] == wide


def test_limit_leaves_headroom_under_the_kernel_cap():
    assert SYSTEM_PROMPT_ARG_LIMIT < LINUX_MAX_ARG_STRLEN - 20_000


def test_brief_leads_the_first_message_before_context_and_request():
    msg = _build_user_msg("what's in your queue?", [{"user": "U1", "text": "earlier"}], brief="RULES")
    assert msg.startswith("<agent_brief>\nRULES\n</agent_brief>")
    assert msg.index("</agent_brief>") < msg.index("Thread context") < msg.index("User message: what's in your queue?")
    assert "<agent_brief>" not in _build_user_msg("hi", None)


def test_run_ask_keeps_a_large_prompt_out_of_the_cli_args(monkeypatch):
    seen = {}

    class FakeClient:
        def __init__(self, options):
            seen["append"] = options.system_prompt["append"]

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

    big = "competitor note\n" * 15_000  # 240,000 bytes
    asyncio.run(
        runtime.run_ask_async(
            text="what's in your queue?",
            channel_id="C1",
            thread_ts="1.0",
            system_prompt_append=big,
            mcp_servers={},
        )
    )
    assert len(seen["append"].encode("utf-8")) < SYSTEM_PROMPT_ARG_LIMIT
    assert seen["query"].startswith("<agent_brief>\n" + big)
    assert "User message: what's in your queue?" in seen["query"]
