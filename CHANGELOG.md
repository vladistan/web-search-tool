# Changelog

## 0.1.2 — 2026-07-07

- Packaging: corrected source-distribution contents and restored full package
  metadata (classifiers, keywords, project URLs). No functional code changes;
  supersedes 0.1.1.

## 0.1.1 — 2026-07-07

- Security: redact provider API keys from CLI error output. Provider SDK
  exceptions embed the full request URL (including `?api_key=...`) in their
  message; the CLI error handler previously echoed the raw exception to stderr,
  leaking the key. Error output now passes through a `sanitize_error()`
  redaction wrapper that masks key values sourced from both environment
  variables and the TOML `[keys]` config.

## 0.1.0 — 2026-06-05

Initial public release. Unified CLI over Tavily, Firecrawl, and SerpAPI for web
search and content fetching (search, news, scholar, jobs, images, videos,
reverse-image, fetch, resolve, research). Includes layered pydantic-settings
configuration, deterministic exit codes, and Sentry monitoring with
per-invocation performance tracing.
