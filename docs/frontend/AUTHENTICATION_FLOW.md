# Authentication flow

Live mode is explicitly selected with `VITE_DATA_MODE=live`. Mock mode remains the default and the public demo remains isolated.

1. Supabase Auth signs in with email and password. The SDK persists and refreshes the session in browser storage. The application never stores passwords.
2. The browser sends the access token to FastAPI as a bearer token. `GET /me` verifies it and returns the PostgreSQL application profile. The profile ID must match the Supabase user ID.
3. The backend verifies signature, issuer, audience, authenticated role and expiry. It allows up to 30 seconds of future issued-at clock skew. Expiry and not-before remain strict. Application roles come from the profile, never editable user metadata.
4. Refresh revalidates the profile. Invalid, expired, denied or unavailable sessions block workspace access. Account changes and sign-out clear user-scoped query caches. Failed sign-out blocks access and offers retry.

Only the public Supabase URL, anon or publishable key and API base URL belong in frontend configuration. Never put service keys, database URLs, signing secrets or provider credentials there. Browser role checks control navigation only. Backend assignment checks remain authoritative.

The [Phase 9.5 review](../PHASE9_5_REVIEW.md) records real hosted sign-in, refresh, authorization and sign-out results and the outstanding migration blocker. Use trusted devices and protect the application against cross-site scripting. See the official [session guide](https://supabase.com/docs/guides/auth/sessions) and [JWT guide](https://supabase.com/docs/guides/auth/jwts).
