# World Without Light Pollution

Run `npm ci --ignore-scripts`, then `npm run dev` on Node 22.23 or later. The server listens on http://127.0.0.1:3000 unless you set PORT. Assets are local, including the Three.js bundle. No credentials are required for the public pages.

## Pages and tools

Edit the eleven Markdown files in `content/pages` and run `node content/generate.js` to rebuild the shared Node and Worker content module. The embed registry in `content/night-lab.js` determines which controls and initial values appear in each article. Navigation and layout live in `content/site.js` and `site.js`.

The county letter stays in the browser. Editing it changes both the clipboard text and the mail draft. The original site supplied no contact recipient or message service, so Contact also opens a local mail draft with the recipient left blank. The original petition has no global signing URL. Configure these details before publishing if available.

## Lighting labs

The six worlds in `public/worlds.js` supply controls, presets and descriptions to `catalog.js` and the interactive viewer. Use `/lumens?scene=phone` to open a specific world. Drag the scene or focus it and use the arrow keys. Plus and minus zoom, and Home restores the camera.

The renderer shares one WebGL 2 context among visible stages. Each stage keeps its camera and a 2D copy of its last frame. Without WebGL 2, Cycles posters remain available and the numerical controls still work. The star field, colors and percentages are educational illustrations. They do not measure an actual sky, installation or health outcome.

- `npm run models` regenerates tiled PBR maps, emissive artwork, six binary glTF files with cameras, six Cycles renders, galaxy texture, thumbnails, icons, the social card and the Tonight still life. After the first build, `npm run models:tonight` regenerates just the still life from the material maps and galaxy texture. The build uses Blender 5.3.0 at `/opt/homebrew/bin/blender`, Python 3 with NumPy and Pillow, and the macOS Arial Bold and Georgia fonts.
- `npm run vendor` rebuilds the local Three.js bundle and copies the license.
- `npm test` checks pages, links, metadata, API contracts, access boundaries and embedded model data. `npm run test:browser` uses headless Chromium with a temporary loopback server. Set CHROMIUM_PATH to an existing executable or install Chromium with Playwright. `npm run worker:check` runs a dry build.

## Public interfaces

The public catalog is available at /api/catalog and /api/view and through list_catalog on /mcp. Public pages negotiate Markdown via Accept. Discovery routes include /llms.txt, /openapi.json and /.well-known/browserui. Before deploying, confirm the operator’s contact address, log retention, hosting and privacy terms.

## Private interfaces

Set OAUTH_ISSUER, OAUTH_JWKS and OAUTH_AUDIENCE in the server environment. Use an external authorization server issuing signed RS256 or ES256 at+jwt access tokens with iss, sub, iat, exp, aud and a space-separated scope. Use the canonical origin followed by /mcp/private as the audience. No browser cookies or fallback to anonymous access. The OAuth authorization server, consent screen and client registration are external.

- /mcp/private supports task_status with tasks:read. start_report and POST /api/tasks require tasks:read and tasks:write. Supply a fresh id of 8–96 URL-safe letters, digits, underscores or hyphens per operation. Reuse it only when retrying the same request.
- GET /api/tasks/{id}?after=1&wait=10000 returns one owner-scoped snapshot. Append /events before the query for a single SSE update. Resume using Last-Event-ID or the after cursor. Long polling is capped at 15 seconds. Stop at a terminal status. These are app endpoints, not the experimental MCP extensions.
- Local tasks persist in local.sqlite. Inline reports are deterministic. With JOBS configured, delivery can repeat. Reuse the operation ID to resume after a queue failure. Configure retry limits, dead-letter handling and monitoring before production.

## Optional Stripe sandbox

Only on HTTPS with OAuth enabled. Configure STRIPE_SECRET_KEY (sk_test_), STRIPE_WEBHOOK_SECRET, ORDER_CAP_CENTS and DAILY_CAP_CENTS. Keep secrets out of source control. POST /api/checkout using checkout:write with JSON containing only id and sku. A permitted order returns a hosted Stripe test checkout URL. The human completes the checkout. No agent wallet, live payments or over-budget overrides are enabled. Orders reserve against a per-subject UTC day limit. If creation is interrupted, retry the same id that day. Reconcile abandoned reservations manually.

Route signed Stripe test events checkout.session.completed and checkout.session.expired to /stripe/webhook. GET /api/orders/{id} with checkout:read retrieves the current state. A return URL never confirms payment. No fulfillment or transfers are performed.

## Cloudflare

Run `npm run worker:check` for a local dry build. Set APP_ORIGIN to the exact deployed HTTPS origin without a trailing slash. For private routes bind DB to D1 and apply lib/cloudflare/schema.sql before enabling OAuth. Optional CATALOG is a KV namespace for public catalog data only. Optional JOBS is a Queue producer with the same Worker configured as consumer. Configure these in wrangler.jsonc with your own resources. Keep private settings in Worker secrets. The default config does not provision resources. Use an edge rate limiter, test tenant isolation and restore backups before going live.
