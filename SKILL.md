---
name: web-search
description: Unified search, fetch, resolve, and deep-research CLI over Tavily, Firecrawl, and SerpAPI. One normalized schema and one command surface for generic web search, seven SerpAPI verticals (news/jobs/scholar/images/videos/reverse-image), a markdownify→tavily→firecrawl fetch cascade, and Tavily deep research.
---

# Web Search Tool

Unified web search, content fetching, and deep research over three providers
with one normalized output schema, deterministic exit codes, and agent-friendly
JSON/escalation/chunking behavior.

## Prerequisites

- Provider API keys (set any you don't have to `SKIP`):
  - `SERPAPI_API_KEY` — all seven SerpAPI verticals
  - `TAVILY_API_KEY` — generic search, one cascade converter, deep research
  - `FIRECRAWL_API_KEY` — generic search, scrape converter

## Setup

```bash
cd web-search-tool
uv sync
uv run web-search-tool --version
```

## Command Reference

### Search & verticals — normalized results

```
web-search-tool search "<query>" [--provider tavily|firecrawl|serpapi] [-n LIMIT] [-f table|json]
web-search-tool news "<query>" [-n LIMIT]
web-search-tool jobs "<query>" [--location "City, ST"] [-n LIMIT]
web-search-tool images "<query>" [-n LIMIT]
web-search-tool videos "<query>" [-n LIMIT]
web-search-tool reverse-image "<image-url>" [-n LIMIT]
web-search-tool scholar "<query>" [-a AUTHOR] [--min-cites N] [--since YEAR] [--until YEAR] [--sort relevance|date|cites] [-n LIMIT]
```

| Command | Description |
|---------|-------------|
| `search` | Generic web search via the selected provider |
| `news` | Google News (source, date, thumbnail) |
| `jobs` | Google Jobs (company, location, via) |
| `images` | Google Images (thumbnail, original, source) |
| `videos` | Google Videos (channel, duration) |
| `reverse-image` | Reverse-image matches for an image URL |
| `scholar` | Google Scholar (authors, year, citations, PDF) with filters |

`--limit/-n` is enforced uniformly across providers. Scholar `--min-cites` and
`--sort cites` over-fetch a pool, then filter/sort client-side.

### `fetch` — URL → markdown through the cascade

```
web-search-tool fetch "<url>" [--compare] [--raw-html] [--order a,b,c]
                              [--stdout] [--out-dir DIR] [--offset N] [--max-bytes N]
                              [-f json|markdown] [--timeout SECS]
```

| Mode | Behavior |
|------|----------|
| default (probe) | `markdownify → tavily → firecrawl`; first success wins |
| `--compare` / `--all` | Run all converters, labeled side-by-side (incl. failures) |
| `--raw-html` | Local markdownify only (errors if chain excludes it) |
| `--order` / `--chain` | Custom comma-separated converter order |

Total chain failure carries the exact string
`Fetch chain completely failed, try using agent-browser`. `--max-bytes`
overflow appends `*OUTPUT TRUNCATED PLS INCREASE THE CAP OR DO CHUNKED REQUEST*`;
pair with `--offset` for deterministic chunked paging.

### `resolve` — search then fetch the top-N URLs

```
web-search-tool resolve "<query>" [--vertical search|news|jobs|scholar|images|videos]
                                  [--limit/--top-n/-n N] [--provider P]
                                  [--stdout] [--out-dir DIR] [--offset N] [--max-bytes N]
```

Auto-resolve mode: a URL that exhausts its chain records an escalation but never
aborts the batch. Exits `0` if any URL resolved, `3` (INPUT) if all failed.

### `research` — Tavily deep cited research

```
web-search-tool research run "<query>" [--model mini|pro|auto] [--file PATH ...]
                                       [--wait] [--interval SECS] [--max-wait SECS]
web-search-tool research status "<request_id>"
```

| Command | Description |
|---------|-------------|
| `research run` | Launch a task; returns `request_id` (or polls with `--wait`) |
| `research run --file` | Attach up to 5 local `.txt`/`.md`/`.json` files as context |
| `research run --wait` | Poll until terminal status or `--max-wait` (then TIMEOUT) |
| `research status <id>` | Look up once; on completion, cited markdown + numbered sources |

### `test` — diagnostics

| Command | Description |
|---------|-------------|
| `test sentry` | Exercise Sentry: emit a span tree + a synthetic exception, flush, report the event id (exit 7 if no DSN) |

## Output Contract

- stdout = payload only; logs → stderr; keys never logged/written.
- TTY → rich table; pipe → JSON; `--format/-f` overrides; `--compact` strips JSON indent.
- Envelope shape: `{command, ok, data}`.
- Exit codes: `0` success, `2` usage, `3` input, `4` not-found, `5` network,
  `6` timeout, `7` config, `1` general.

## Configuration

Precedence **flag > env > config file > default**. Tool settings use the
`SEARCH_TOOL_` prefix; provider keys use bare names. A key value of `SKIP` opts a
provider out of validation; requesting a vertical only that provider serves
fails with a SKIP-conflict error. Optional config at
`~/.config/web-search-tool/config.toml` (override via `WEB_SEARCH_TOOL_CONFIG`).

| Env Var | Default | Purpose |
|---------|---------|---------|
| `SEARCH_TOOL_DEFAULT_PROVIDER` | `serpapi` | Provider for generic search/resolve |
| `SEARCH_TOOL_TIMEOUT` | `20` | Per-request timeout (seconds) |
| `SEARCH_TOOL_DEFAULT_FORMAT` | _(auto)_ | `table`/`json`; auto-detects TTY |
| `TAVILY_API_KEY` / `FIRECRAWL_API_KEY` / `SERPAPI_API_KEY` | (required or `SKIP`) | Provider keys |
| `SENTRY_DSN` | (unset) | Enables Sentry error tracking + tracing only when set |
| `SENTRY_ENVIRONMENT` | `local` | Deployment tag on Sentry events |
| `SENTRY_TRACES_SAMPLE_RATE` | `1.0` | Transaction sampling, 0.0–1.0 |

Sentry settings also live under a `[monitoring]` table in the config file. When a
DSN is set, each invocation becomes a transaction with child spans around every
outbound call (rich non-secret data; keys never attached). Run `test sentry` to
verify delivery end to end.

## Known Limitations

- All seven verticals are SerpAPI-backed in v1; routing is via a single capability map.
- `reverse-image` needs a publicly reachable image URL — local images aren't yet
  supported; local image upload is not yet available.
- `fetch`/`resolve` default their output directory to the current directory.
