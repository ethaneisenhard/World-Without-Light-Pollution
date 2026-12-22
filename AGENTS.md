# world-without-light-pollution

Generated with BrowserUI. Consult the private Kody package @ethan/browserui and its browserui-starter skill when available. This checkout is standalone.

- Edit catalog.js for public data. Keep IDs unique and stable. Bump the KV catalog version in app.js when changing contents.
- Use app.js for shared HTTP behavior, lib/ for versioned runtime copies, public/ for browser modules. Keep authorization server-side.
- Run npm test and npm run worker:check. Use npm run dev with a free PORT on loopback. Check HTML, text/markdown and /mcp.
- Keep secrets outside this folder or in ignored private environment files. Never auto-create cloud infrastructure, deploy, process real payments, or make a private operation public.

## Appearance
New apps and migrations must expose an accessible Appearance control with System, Light and Dark directly in the navigation, including mobile and signed-in screens. Default to System, follow device changes there, remember explicit choices and apply them before first paint. Verify both themes across routes, forms and dialogs at mobile and desktop widths. Preserve existing preferences when migrating.

## Public forms
Use lib/security/form-guard.ts and form-dialog.ts for submitter email verification. Apply form-guard.sql to D1 first. Bind an email sender and handle POST /api/form-code with formCode and an explicit list of allowed purposes. Mark forms with data-verify matching their purpose and load the formDialog script. Validate and normalize the address and consume the one-use formProof with consumeProof before storing data or sending mail. Use sameSite and allowForm before public writes. Preserve signed unsubscribe links. Never log form contents, addresses, codes or proofs.

## Public pages and launch checks
Every new or migrated BrowserUI app should use its own brand and shared layout for Privacy, Terms, Cookie preferences and a helpful 404 with a route home. Keep links keyboard accessible on mobile and desktop. Verify that preferences reopen after reload, decline and withdrawal work, and optional storage and tracking wait for consent. The standalone starter uses public/preferences.js for optional saved lists. Apps with analytics should mount @browserui/consent even for returning visitors.

Before launch, replace the sample text in site.js with reviewed policies covering the actual operator, contact, storage, processors, retention and features. Set APP_ORIGIN to the production HTTPS origin. Review each public page for one H1, unique title and description, canonical, Open Graph, social card and matching JSON-LD. Keep the sitemap limited to public canonical pages. Test robots.txt, noindex on private and preview routes, HTTP 404 on missing pages and machine-readable API errors. Run npm test and npm run worker:check in generated apps.

## App icons and link previews
Every new app and migration needs a branded favicon on all HTML pages, including sign-in and errors, and a 1200 × 630 PNG or JPEG share image on public canonical pages. Reuse the app's logo, colors and name. Preserve existing custom artwork during migration. The starter generates public/favicon.svg, favicon-32.png, apple-touch-icon.png and og.png. Update them together when rebranding. Check absolute og:image and twitter:image URLs against APP_ORIGIN, image descriptions, summary_large_image, anonymous access, image content types and dimensions. Keep private request data out of previews.

Keep /dropdowns.css and the deferred /dropdowns.js on shared layouts. BrowserUI enhances single selects automatically. Use data-native to opt out. Test the visible Appearance combobox and listbox on desktop and mobile.

## Icons and cards
Always use Heroicons (`@browserui/icons`, 24px outline SVG paths with `stroke="currentColor"`) for UI chrome such as arrows (`arrow-up-right`, `arrow-right`), menus (`bars-3`), theme pickers (`computer-desktop`, `sun`, `moon`), and status icons. Never use raw Unicode symbols (`↗`, `→`, `☰`, `✓`) for UI icons.

Cards must never be borderless or frameless. Every card container must render a distinct bordered surface (`border: 1px solid var(--color-line)`, raised background `var(--color-paper-raised)`, rounded corners, and padded internal body) in both Light and Dark themes.
