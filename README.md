# agent-tools

Shared MCP servers and standard runtime for Dan's Slack-driven agents.

## Why this exists

All 11 agents (fpa, cos, strategy, revops, video, web, content-review, pmm, marketing-recruiter, social, ea) historically copy-pasted the same tool modules and run loop. Bugs got fixed in one repo and never made it to the others. Slack reliability suffered as a result.

This package centralizes:

- **Standard runtime** (`agent_tools.runtime`): one wrapper around `ClaudeSDKClient` that every agent uses. Handles the agent loop, error-into-Slack hook, telemetry, memory injection, and the `claude_code` system-prompt preset.
- **Cost telemetry** (`agent_tools.cost_telemetry`): the canonical per-call LLM cost emitter. Computes cost_usd from a per-MTok price table and captures an `agent_llm_call` PostHog event with the agent name as the dimension. Fire-and-forget, never raises. Agents on the runtime get it for free via `AGENT_NAME` (or the `agent_name=` argument).
- **MCP servers** (`agent_tools.slack`, `agent_tools.snowflake`, `agent_tools.notion`, `agent_tools.drive`, `agent_tools.google`, ...): one canonical implementation per service, imported by every agent that needs it.
- **Smoke-test harness** (`agent_tools.smoke`): pre-deploy probe that catches token expiry, schema drift, and MCP misconfiguration before users hit it in Slack.

## Layout

```
agent_tools/
  runtime.py            # ClaudeSDKClient wrapper, run_ask() entry point
  cost_telemetry.py     # per-call LLM cost events -> PostHog (agent_llm_call)
  smoke.py              # smoke-test harness
  legacy.py             # wrap_legacy_tools(): flat TOOLS + dispatch -> one MCP server
  slack/
    client.py           # Slack API wrapper (lifted from fpa-agent-cloud)
    mcp.py              # MCP server: post_in_thread, list_channel_messages, get_thread
  snowflake/
    client.py           # Snowflake key-pair auth + query()
    mcp.py              # MCP server: snowflake_query
  notion/
    client.py           # Notion search/read/write helpers
    mcp.py              # MCP server: notion_search, notion_get_page, notion_query_database, notion_create_db_row, notion_update_page, notion_append_to_page, notion_replace_page_content
  drive/
    client.py           # Google Drive read-only via OAuth user token
    mcp.py              # MCP server: drive_search_files, drive_get_file_metadata, drive_read_file_content, drive_list_recent_files
  google/
    client.py           # Google REST client: GA4, Search Console, Tag Manager, YouTube (OAuth refresh token, ADC, or GOOGLE_API_KEY for public YouTube reads only)
    mcp.py              # MCP servers, one per product: ga4_server, gsc_server, gtm_server, youtube_server
  linear/
    client.py           # Linear context bus: read_context, post_handoff, open_objective
  mission_control.py    # Mission Control inbox bridge over Linear: post_to_inbox, read_inbox, inbox_mcp_server
  browser.py            # headless page capture (Playwright): profiles, error collector, screenshots, computed styles
```

## Usage from an agent

```python
from agent_tools.runtime import run_ask
from agent_tools.slack.mcp import slack_server
from agent_tools.snowflake.mcp import snowflake_server
from agent_tools.notion.mcp import notion_server
from agent_tools.drive.mcp import drive_server

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.md").read_text()

def handle_slack_message(text, channel_id, thread_ts, thread_context=None):
    return run_ask(
        text=text,
        channel_id=channel_id,
        thread_ts=thread_ts,
        system_prompt_append=SYSTEM_PROMPT,
        mcp_servers={
            "slack": slack_server,
            "snowflake": snowflake_server,
            "notion": notion_server,
            "drive": drive_server,
        },
        thread_context=thread_context,
    )
```

## Installation

This is a private package, not on PyPI. Each agent adds it to its `requirements.txt` as a git dependency:

```
agent-tools @ git+https://github.com/danstotts-ops/agent-tools.git@main
```

For local development, install in editable mode:

```bash
pip install -e ~/agent-tools
```

## Environment variables

Each MCP server reads its own credentials from env. Agents must set these in `.env` (local) or Railway env (prod):

- **Slack**: `SLACK_BOT_TOKEN`, `SLACK_USER_TOKEN`
- **Cost telemetry**: `AGENT_NAME` (identity on the `agent_llm_call` event; without it the runtime skips emission). Optional: `POSTHOG_PROJECT_API_KEY` / `POSTHOG_CAPTURE_URL` override the embedded public capture token and endpoint; `AGENT_COST_TELEMETRY_DISABLED=1` turns emission off.
- **Snowflake**: `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PRIVATE_KEY`, `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE`, `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`
- **Notion**: `NOTION_API_TOKEN`
- **Drive**: `DRIVE_ACCESS_TOKEN`, `DRIVE_REFRESH_TOKEN`, `DRIVE_OAUTH_CLIENT_ID`, `DRIVE_OAUTH_CLIENT_SECRET`
- **Linear**: preferred is `LINEAR_CLIENT_ID` + `LINEAR_CLIENT_SECRET` for the fleet's OAuth app (client credentials), so writes show as the app. Otherwise `LINEAR_API_KEY` (falls back to `COS_LINEAR_API_KEY`), and writes show as the key's owner. Optional `AGENT_LINEAR_TEAM` overrides the default team key `MAGENT`.
- **Mission Control inbox**: `MC_INBOX=1` (or `true`, `yes`) adds the `mission-control` MCP server to every `run_ask`. Off by default. Needs `AGENT_NAME` (or `agent_name=`) and the Linear app credentials (`LINEAR_CLIENT_ID` + `LINEAR_CLIENT_SECRET`); a personal key is refused.

## What's NOT here yet

These MCP servers will be added in subsequent phases as agents need them:

- `hubspot` — HubSpot via Snowflake mirror (currently in fpa-agent-cloud)
- `posthog` — PostHog product analytics (fpa, revops)
- `ramp` — Ramp expense data (fpa, cos)
- `linkedin_ads` — LinkedIn ads spend (fpa, social)
- `gong` — Gong call transcripts (revops, marketing-recruiter)
- `fireflies` — Fireflies meeting summaries (cos, ea)
- `gmail` — Gmail read/draft (ea)
- `calendar` — Google Calendar (ea, cos)
- `mode` — Mode Analytics SQL pulls (revops, fpa)

The pattern is identical: lift the existing `*_tools.py` from whichever agent originally implemented it, drop it in `agent_tools/<service>/client.py`, write the `mcp.py` wrapper.

## Status

**Phase 1 (in progress).** Foundation + slack/snowflake/notion/drive servers. fpa-agent will be the first agent migrated onto this package as proof-of-pattern; the rest follow in their own PRs.

## Brand tokens (`agent_tools.brand`)

Runpod's colours, typefaces, weights and dark/light themes, read from the public brand.json instead of hard-coded hex codes. Same loader and rules as the marketing plugin's runpod-decks skill.

```python
from agent_tools import brand
brand.BRAND["purple"]        # "#5D29F0", Runpod Purple
brand.BRAND["midnight"]      # "#000010", Runpod Black (there is no #000000)
brand.THEMES["dark"]["bg"]   # slide/page background for dark surfaces
brand.TYPEFACE               # primary family
brand.source_used()          # "brand", "s3", "github", "env" or "snapshot"
```

Resolution, first that loads wins: `BRAND_JSON_PATH` (local file), https://brand.runpod.io/brand.json, the same file from S3 (https://runpod-brand-json.s3.us-east-1.amazonaws.com/brand.json), the private raw GitHub URL when `GITHUB_TOKEN` is set, then the bundled `brand.snapshot.json`. Network reads are cached 24 hours; `BRAND_JSON_OFFLINE=1` skips the network (tests should set it). Deprecated colours are never loaded. Refresh the snapshot from https://brand.runpod.io/brand.json when the canon changes.

## Linear context bus (`agent_tools.linear`)

Agents share work state through one Linear team (`MAGENT`).

Identity: with `LINEAR_CLIENT_ID` and `LINEAR_CLIENT_SECRET` set, each process mints a 30-day app-actor token through the client_credentials grant, and every issue, comment, and label it writes is attributed to the app rather than a person. The token is cached in process and re-minted a day before expiry or after an auth failure. Every process sharing the app must request the same scopes (`APP_SCOPES = "read,write"`), because changing scopes revokes the app's live tokens, and rotating the client secret does too. `linear.auth_mode()` returns `app`, `api_key`, or `misconfigured`.

The conventions:

- One issue per objective, never one per scheduler tick. The label `agent:<slug>` names the owner.
- The issue description is the brief: goal, inputs, definition of done.
- Comments are the handoff log, written with `post_handoff` so they share one shape.
- A project document titled "Current state" is the standing context for a program.
- `blocks` relations carry dependencies between agents.

```python
from agent_tools import linear

ctx = linear.read_context("web")              # open issues, recent comments, blockers, project state
prompt = ctx["markdown"] + "\n\n" + user_ask if ctx["ok"] else user_ask

linear.post_handoff("MAGENT-123", "web", "Audited /pricing on mobile 4G",
                    findings=["LCP 3.1s, hero image is the LCP element"],
                    next_steps=["swap hero to AVIF"], state="In Review")

linear.open_objective("web", "Audit /pricing CWV", "Goal: LCP under 2.5s", requested_by="cos")
```

Every call returns `{"ok": bool, ...}` and never raises. `post_handoff` skips a handoff already on the issue, and `open_objective` returns the open issue instead of filing a duplicate. Everything this module writes starts with an `<!-- agent-handoff:v1` or `<!-- agent-objective:v1` marker; a webhook that ingests Linear events must drop bodies where `linear.is_agent_generated(body)` is true.

## Mission Control inbox bridge (`agent_tools.mission_control`)

Mission Control listens only on 127.0.0.1 on Dan's Mac, so a deployed agent cannot call it. It files a Linear issue instead, and Mission Control polls for those issues every 2 minutes while the app runs, imports each one into Dan's inbox, and comments the outcome back. The wire contract is `docs/linear-inbox.md` in the mission-control repo (version `mc-inbox:v1`); change both sides together.

Each request is one MAGENT issue labeled `agent:<slug>` and `mc:inbox`, titled with the item title, plus one comment the app writes right after it. Anyone in the workspace can edit an issue's description and labels, so neither carries data: the description is one human sentence, and the request lives in the comment, which only its author can edit. That comment is the `<!-- mc-inbox-request:v1 -->` marker line and a fenced `json` block holding `agent` and the item; Mission Control reads only the first app-written request comment and takes the agent from it. In the block `<`, `>` and backticks are written as `\u` escapes, so the text round-trips exactly and still cannot close the fence or forge a marker. If the comment fails, the issue is canceled and the call raises. Mission Control answers with comments that start with `<!-- mc-inbox-imported:v1 -->`, `<!-- mc-inbox-refused:v1 -->` or `<!-- mc-inbox-resolution:v1 action=<action> -->`.

```python
from agent_tools import mission_control as mc

mc.post_to_inbox("web-agent", "question", "Ship the /pricing hero variant B?",
                 "B lifted CTR from 2.1% to 2.5% over 14 days.", kr_slug="none",
                 blocking=False, default_answer="Ship B")      # {"ok": True, "identifier": "MAGENT-123", "url": ...}

mc.read_inbox("web-agent")    # [{"identifier", "url", "title", "kind", "status", ...}], newest first
```

Field limits match Mission Control's `inboxPostShape`: `kind` is notify, question or review; `title` 5 to 140 characters; `body` 1 to 4000; `kr_slug` up to 80; `blocking` and `default_answer` (up to 1000) on questions only; `deadline` up to 40; `if_nothing` up to 300; `red` a boolean. A bad argument raises `InboxValidationError` before any network call, and an agent gets 10 posts per rolling hour per process (`InboxRateLimitError` after that). `read_inbox` reports `pending`, `imported`, `resolved` (with `action`, `text`, `resolved_at`) or `refused` (with `reason`). Only comments written by the app itself count, for ownership and for status: a marker typed by a person or another integration changes nothing. Both calls refuse to run unless the Linear client is in app mode (`LINEAR_CLIENT_ID` + `LINEAR_CLIENT_SECRET`), because Mission Control refuses any `mc:inbox` issue the app did not create; a personal `LINEAR_API_KEY` raises `InboxAuthError`.

In the runtime, set `MC_INBOX=1` on a service and `run_ask` adds `inbox_mcp_server(agent_name)` as the `mission-control` server, with `post_to_inbox` and `read_inbox` tools. The agent comes from `agent_name` or `AGENT_NAME`, never from the model, and a server the caller already named `mission-control` is left alone. Bumping the pin changes nothing until the variable is set. Imports happen only while Mission Control is running, so a request posted while the Mac sleeps waits in Linear.

## Browser capture (`agent_tools.browser`)

One way for the fleet to open a rendered page. Audit and rationale: `docs/browser-capture-audit-2026-11-26.md`.

```python
from agent_tools.browser import Browser, PageCheckError, computed_styles, screenshot

with Browser() as browser:
    try:
        with browser.page("https://www.runpod.io/pricing", profile="mobile") as (page, capture):
            styles = computed_styles(page, ["h1"], ["color", "font-family"])
            screenshot(page, "captures/pricing-mobile.png", full_page=True)
    except PageCheckError as exc:
        print(exc.kind, exc)
print(capture.status, capture.errors, capture.failed_requests)
```

- Profiles: `mobile` is 390x844, DPR 3, touch. `desktop` is 1440x900. Both send a real Chrome user agent, because beacons 403 HeadlessChrome.
- Default wait is `networkidle_fallback`: networkidle first, then on timeout only, load plus a 2s settle. The other waits are `load_settle`, `load`, `networkidle`, and `domcontentloaded`.
- `PageCheckError` wraps any Playwright error from navigation or from your inspection code. `.kind` keeps the original class name. An HTTP 500 is not an error; read `capture.status`.
- URL guard: `page()` accepts only http(s) URLs. It refuses credentials, backslashes, whitespace, and control characters, plus hosts that are, resolve to, or fail to resolve to anything other than public addresses (loopback, private, link-local, metadata). It checks again after redirects and raises `UnsafeURLError`, which is a `PageCheckError`. Pass `allow_private_hosts=True` only for local test targets. The browser still issues a redirected request, and subresources and DNS rebinding are not filtered, so untrusted URLs also need egress policy on the container.
- `BrowserUnavailable` means Playwright isn't installed. A Chromium launch failure raises as-is.
- The module is standalone (stdlib plus Playwright, enforced by a test). An agent that needs nothing else from this package can install it lean:

```dockerfile
RUN pip install -r requirements.txt \
    && pip install --no-deps "agent-tools @ https://github.com/danstotts-ops/agent-tools/archive/<sha>.tar.gz" \
    && python -m playwright install --with-deps chromium
```

  Pin `playwright==1.55.0` (`PLAYWRIGHT_VERSION`) in the agent's own requirements.
