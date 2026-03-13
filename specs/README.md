# Specs

This directory is for browser test plans that Claude Code can turn into Playwright specs.

Recommended flow:

1. Write or generate a plan as a markdown file in this directory.
2. Keep each scenario independent and aimed at the deployed site.
3. Store generated tests under `tests/`.

Before running tests, set `PLAYWRIGHT_BASE_URL` to the deployed site URL.

Example:

```bash
export PLAYWRIGHT_BASE_URL="https://your-site.example"
npm test
```
