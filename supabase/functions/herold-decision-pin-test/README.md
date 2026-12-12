# Herold pin trial
The web client routes pin-related actions to the two trial functions only on
rabenruf-test.vercel.app (excluding native and standalone). The original edge
functions and their routes remain in use elsewhere. Both trial functions
require a confirmed administrator token; do not disable gateway JWT verification.
The trial uses the same database for genuine approvals; automated tests use
fixtures and must never create or modify real calendar events.

France uses the official IGN Geoplateforme. Geoapify is an optional fallback
and runs only with GEOAPIFY_API_KEY configured as a Supabase Edge secret.
Without a verified match, the event stays in the calendar, lat/lng are null,
and the Herold dashboard lists it under Pin pruefen. Valid prior pins are kept
when venue, address, locality, postal code and country have not changed.

Run the deterministic resolver tests with Node.js 24:
`node --test supabase/functions/herold-decision-pin-test/pin.test.mjs`.
Optionally record the exact IGN Domfront response into domfront.json and run
with RUN_LIVE_FIXTURE=1. Do not store provider credentials in the repository.
