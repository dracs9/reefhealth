# Marine AI deployment

[Production](https://marine-ai-vert.vercel.app) runs on the personal Vercel Hobby project marine-ai. Run commands from web/frontend with Node 24 and npm. Only this directory is uploaded. There is no Git auto-deploy. Keep the project personal and noncommercial within free usage limits.

## Local setup

Run npm ci, copy .env.example to .env.local (merge if it exists), then npm run dev. Open http://localhost:3000. Keep credentials out of source control. The standalone output remains available for Docker. For a local production check run npm run typecheck, npm run build and npm start. In a second terminal run npx playwright install chromium and node e2e/public.cjs http://localhost:3000.

## Configuration

Set these variables in both Preview and Production and rebuild when they change.

| Variable | Hosted setting | Purpose |
| --- | --- | --- |
| NEXT_PUBLIC_DEMO_MODE | true | Show Explore Demo and redirect account, report and app routes to /demo. |
| NEXT_PUBLIC_SITE_URL | https://marine-ai-vert.vercel.app | Absolute origin without a trailing slash for social metadata and sitemap. |
| BACKEND_URL | unset | Server-side FastAPI origin for live builds only. |

Demo Mode has two fictional stations with seven daily clips each. All dashboard values are illustrative. The existing homepage snapshot is separate. No account, real upload, inference, storage or physical station is used. Selecting a site or clip changes local state only.

## Live integration

Follow web/README.md from the repository root for the FastAPI stack. Host the API, worker, model, database, Redis and storage separately. Configure secure cookies, the frontend origin, email, signed storage URLs and bucket CORS there. Keep secrets on the server. Set BACKEND_URL to the HTTPS API origin without /api and set NEXT_PUBLIC_DEMO_MODE=false. Rebuild and test sign-in, refresh, signed uploads, analysis and report sharing before releasing. The browser uses the same-origin /api rewrite. Local development defaults to localhost port 8000 when demo is off. Production without an origin falls back to demo. For an outage use /demo directly or restore the demo setting and redeploy. Live workflows have not been verified against a hosted backend.

## Release

1. Run npm ci, npm run build and npm audit --omit=dev.
2. Run npx vercel login if needed. On a new checkout run npx vercel link --project marine-ai and select the existing personal Hobby project. The project root is the current frontend directory. Use native Next.js, npm ci and the default Next.js output.
3. Run npx vercel deploy --environment preview. Check the preview while signed in, including a direct reload of /demo. For protected previews use npx vercel curl /demo --deployment PREVIEW_URL.
4. Run npx vercel deploy --prod and wait for Ready. Run node e2e/public.cjs https://marine-ai-vert.vercel.app for demo releases. Check robots.txt and sitemap.xml. Roll back via the previous working deployment in Vercel if verification fails.
