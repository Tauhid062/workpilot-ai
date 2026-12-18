# WorkPilot AI — Frontend

React 19 + TypeScript + Vite single-page app for WorkPilot AI.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api and /ws to the backend
npm test           # Vitest unit/component tests
npm run typecheck  # tsc project references
npm run build      # production build in dist/
```

Environment variables live in the repository-root `.env` (see `.env.example`).
The Vite dev server proxies `/api` and `/ws` to `VITE_API_PROXY_TARGET`
(default `http://localhost:8000`) so the app stays on one origin.

See the [root README](../README.md) for the full project documentation, demo
accounts and deployment instructions.
