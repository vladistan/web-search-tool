# Contributing to web-search-tool

## Development Setup

### Prerequisites

- Python >= 3.13
- [uv](https://docs.astral.sh/uv/) package manager
- Provider API keys for live tests (any you lack can be set to `SKIP`):
  `SERPAPI_API_KEY`, `TAVILY_API_KEY`, `FIRECRAWL_API_KEY`

### Initial Setup

```bash
cd web-search-tool

# Install all dependencies including dev tools
uv sync --extra dev

# Install pre-commit hooks (configured at repo root)
pre-commit install

# Verify installation
uv run web-search-tool --help
```

### Environment Configuration

Provider keys are read from the environment, an optional TOML config
(`~/.config/web-search-tool/config.toml`), or `--config`. Precedence is
**flag > env > config file > default**. See [`config.example.toml`](config.example.toml).

For Sentry error tracking + performance tracing (optional — activates only when a
DSN is set). Configure via env or a `[monitoring]` table in the config file, with
the same precedence as everything else:

```bash
export SENTRY_DSN=your_dsn_here
export SENTRY_ENVIRONMENT=local          # optional
export SENTRY_TRACES_SAMPLE_RATE=1.0     # optional, 0.0–1.0
```

When enabled, each invocation is wrapped in a transaction with child spans around
outbound calls. Span data must stay non-secret — the `span()` helper in
`core/monitoring.py` redacts string values as defense-in-depth, but don't rely on
that: never pass a key as span data. Verify a live setup with `web-search-tool
test sentry` (emits a span tree + a synthetic exception, then reports the event id).

**Never commit credentials.** Use environment variables or a local `.envrc`
(git-ignored). The `config.toml`, `.envrc`, and `.env` files are all ignored.

## Development Workflow

### Running Tests

```bash
uv run pytest                          # unit tests (live tests auto-skip without keys)
uv run pytest -m live                  # opt-in tests against the real provider APIs
uv run pytest --cov=web_search_tool --cov-report=term-missing
```

Unit tests use hand-crafted fixtures under `tests/fixtures/` — they never make
network calls and never require a key. Live tests are marked `@pytest.mark.live`
and are skipped unless the relevant key is present.

### Quality Gates

All of these must be clean before committing:

```bash
uv run ruff check .                    # lint
uv run ruff format --check .           # formatting
uv run mypy --strict src/web_search_tool
```

Coverage gates: **100%** on pure decision logic (capability map / SKIP
validation, cascade fall-through, chunking + cap, config precedence, exit-code
map) and **> 85%** overall.

## Code Conventions

- **Logs go to stderr; stdout carries only the payload.** Never `print()` to
  stdout outside the sink layer; use `structlog` (stderr) for diagnostics.
- **API keys are never emitted** to logs, output, or written files — the logging
  pipeline redacts configured key values. The `SKIP` sentinel is not a secret.
- **Errors carry exit codes.** Raise a `WebSearchError` subclass; the CLI
  boundary maps it to a deterministic, category-specific exit code.
- **Routing is data, not branches.** Add verticals via the capability map, not
  ad-hoc `if`/`else`.
- **Tests have no type annotations** (project test convention) and inject clocks
  / existence checks for determinism rather than patching globals.

## Adding a Provider or Vertical

1. Add the `Vertical` enum value and any result subtype in `core/models.py`.
2. Register routing in `core/capabilities.py` (`CAPABILITY_MAP`).
3. Implement the normalizer in `providers/<provider>.py` (pure over the response
   dict; lazy-import the SDK).
4. Wire the command in `cli/commands/` and register it in `cli/main.py`.
5. Add a fixture under `tests/fixtures/` and a unit test over the normalizer.

## Scope

This package is published on PyPI. Install it with:

```bash
pip install web-search-tool
```

Contributions are welcome. Please open an issue or pull request on the project repository.
