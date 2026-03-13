# Playwright Website Tests

This repository is set up to test an already deployed website with Playwright.

## What is configured

- Playwright test runner
- Claude Code MCP wiring in `.mcp.json`
- A smoke test template in `tests/example.spec.ts`
- A place for test plans in `specs/`

## What you need to provide

Set the deployed target URL before running tests. You can put it in `.env`:

```bash
PLAYWRIGHT_BASE_URL="https://your-site.example"
```

## Commands

```bash
npm test
npm run test:ui
npm run test:headed
npm run test:debug
```

## Notes for Claude Code

- `.mcp.json` already registers the Playwright MCP server.
- Use `specs/` for test plans and `tests/` for generated specs.
- The root `seed.spec.ts` can be used as a seed template for generated tests if you want to keep generated tests consistent.