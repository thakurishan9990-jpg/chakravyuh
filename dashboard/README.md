# Chakravyuh 3D
React 18 and Vite. Use Node.js 22.12 or 24. Extract into a new directory, then run these commands inside dashboard.

    cp .env.example .env
    npm ci
    npm run dev

Run npm test for API fallback and transaction stream checks. Run npm run build to generate dist. The included Vercel rewrite supports direct route links.

The example settings use the FastAPI backend in this repository. Set VITE_USE_MOCK=true to run without it. All data is synthetic in both modes. The live feed and case study are simulations. Feedback in mock mode is in memory. The investigator uses scripted evidence in mock mode. Try ACC-NF-20417. Select graph nodes or lines to inspect them. Drag to orbit, use arrow keys on a focused canvas, or use the account selector. Zoom controls are inside the map.

With VITE_USE_MOCK=false the client calls /api on VITE_API_URL. If a request times out, cannot connect or returns a 5xx, the client uses mock data for it, logs a console warning naming the endpoint, and marks every affected panel and the top bar with a blue "Demo data" badge. A 4xx is shown as an error. The crypto bridge shows each detected chain's cash-out as an off-ramp wallet with a simulated address. The live feed replays stored transfers and stamps each with the time it appears.

## Scrolling console
The landing page leads into eight sections on one scrollable page. The sticky tab bar jumps between sections. The Overview bank towers filter connected routes, alerts, the feed and the account graph. The tower heights represent outgoing volume. Use All banks to reset the filter.

Live Feed starts with 36 events and retains 60. Select a chart point or a row to pause and inspect it. Resume restarts the stream. The chart uses a square-root amount scale for visibility. Its headline volume is the sum of up to 36 matching transfers. Session counters cover all banks. Bank map amounts come from the separate synthetic graph snapshot.
