---

## name: cloudflare-pages
description: >-
  Deploy web projects to Cloudflare Pages using the wrangler CLI.
  Use when the user wants to build and deploy a website, landing page,
  small web tool, or lightweight full-stack app with free hosting.
  Covers Pages Functions (serverless API), Workers KV (key-value store),
  and D1 (SQLite database). Trigger keywords: deploy website, Cloudflare,
  Pages, serverless, free hosting, static site, KV, D1.

# Cloudflare Pages Deployment

## When to use Cloudflare Pages

- Static sites, landing pages, small tools, verification systems
- Need backend API without a dedicated server (Pages Functions)
- Need simple storage (KV for key-value, D1 for relational/SQL)
- Project fits within the free tier

## Environment check (do this first)

Before starting any project work, verify the environment:

```bash
# 1. Check wrangler
npx wrangler --version
# Not installed → npm install wrangler --save-dev

# 2. Check auth
npx wrangler whoami
# Not logged in → npx wrangler login (opens browser, user clicks once)
```

Only proceed with project setup after both checks pass.

## Free tier limits (for technical decisions)


| Resource                    | Free limit      |
| --------------------------- | --------------- |
| Pages static requests       | Unlimited       |
| Pages Functions invocations | 100,000 / day   |
| KV reads                    | 100,000 / day   |
| KV writes                   | 1,000 / day     |
| KV storage                  | 1 GB            |
| D1 rows read                | 5,000,000 / day |
| D1 rows written             | 100,000 / day   |
| D1 storage                  | 5 GB            |


**KV vs D1 decision:** KV for simple read-heavy lookups (config, allowlists). D1 when you need filtering, aggregation, or SQL queries.

## Key CLI commands

```bash
# Local development (reads bindings from wrangler.toml)
npx wrangler pages dev public --port 8788

# Deploy to production
npx wrangler pages deploy public --project-name <name>

# D1 database
npx wrangler d1 create <db-name>
npx wrangler d1 execute <db-name> --local --file=migrations/001.sql
npx wrangler d1 execute <db-name> --remote --file=migrations/001.sql
```

## Gotchas

1. **Local dev bindings:** Use `wrangler pages dev` without `--kv` or `--d1` flags. Let `wrangler.toml` manage all bindings. Adding manual flags creates separate local instances that don't share data with the toml-configured ones.
2. **Local D1 state:** Clearing `.wrangler/state/` (or first run) means the local D1 has no tables. Always re-run migrations locally after a clean state:
  ```bash
   npx wrangler d1 execute <db-name> --local --file=migrations/001.sql
  ```
3. **Non-blocking writes:** Use `context.waitUntil()` for logging or analytics writes so they don't slow down the user-facing response:
  ```javascript
   const response = json({ ok: true });
   context.waitUntil(
     env.DB.prepare('INSERT INTO logs (...) VALUES (...)').bind(...).run()
   );
   return response;
  ```
4. **D1 datetime is UTC:** `datetime('now')` in D1 SQL returns UTC. Keep this in mind when displaying times to users in a specific timezone.

