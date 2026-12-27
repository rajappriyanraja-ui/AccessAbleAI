# AccessAble AI

Inclusive mobility planning interface. This repository contains the frontend source recovered from the live Embarko static app (v16), plus a Vite development/build setup.

## Run locally

```bash
npm install
npm run dev
```

Create a production build with `npm run build`.

## Current features

- Overview dashboard and navigation
- Manual accessibility checklist (not a certified audit)
- Place lookup using OpenStreetMap Nominatim
- Route lookup using the public OSRM routing service
- Nearby food, accommodation and facility search using Overpass
- Community report and profile forms
- Backend connectivity banner with retry and local browser-storage fallback

## Important integration status

This source snapshot is the frontend only. The live static app does **not** include its FastAPI backend, database migrations, or deployment configuration. Reports/profile use browser localStorage when the API is unreachable; this is not cross-device sync.

Google sign-in is not implemented in this v16 source. To restore it, configure an OAuth provider (for example Firebase Authentication or Google Identity Services), set the authorised web origin in the provider console, and supply the public client configuration through environment variables. Never commit OAuth client secrets or service-account keys.

The route planner currently obtains an OSRM route for distance/time, but the embedded OpenStreetMap iframe is a map view with a destination marker rather than a rendered route polyline. The mobility preference is collected but is not yet used by a wheelchair-accessible routing engine. Do not treat the displayed route as accessibility-verified.

## External services and attribution

- Map tiles: OpenStreetMap
- Geocoding: Nominatim
- Nearby places: Overpass API
- Routing estimates: OSRM demo service

Public demo endpoints have usage limits and are not a production SLA. For production, use a hosted backend, persistent database, rate limiting, provider-compliant geocoding, and a routing service that supports the required mobility profile.

## Repository scope

No API keys, OAuth secrets, database credentials, or user data are included.
