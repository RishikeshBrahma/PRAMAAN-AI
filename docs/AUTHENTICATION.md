# Authentication design

## Phase 2 local workflow

The API accepts bearer JWTs signed with a local mock secret. The local token utility issues one-hour tokens for synthetic identities. The API verifies the signature, issuer, audience, expiry and token use, then looks up the role in the repository. Token role claims have no authority.

Run `python -m app.dev_tokens init` from `backend` to create a random secret in the root `.env` when that file does not exist. If `.env` already exists, add a random `MOCK_JWT_SECRET` of at least 32 characters. Keep it local. The utility accepts `admin`, `supervisor`, `worker`, `expert`, `other-worker` and `other-supervisor` as identities. The synthetic worker ID is `00000000-0000-0000-0000-000000000003`.

The API restricts this mode to `local` and `test`. Without a configured secret the API uses an ephemeral secret, so separately issued tokens require the configured `.env` secret. The in-memory repository and its idempotency records last for one process.

## Proposed Supabase flow

1. React signs in through the Supabase Auth client using the project URL and publishable key. Use the configured redirect and PKCE flow for redirect-based sign-in. The client sends the current session access token in `Authorization: Bearer <token>` to FastAPI and refreshes the session through Supabase when needed.
2. The Streamlit console can accept an access token for testing. When real sign-in is added, its server-side Supabase client can sign in with the user’s credentials and retain the session in that user’s Streamlit session state. Refresh through Supabase, clear state on logout, and avoid storing passwords or logging tokens.
3. FastAPI verifies the token against the configured Supabase project. For asymmetric signing keys, use the project JWKS endpoint, an explicit algorithm allowlist, issuer, audience and expiry checks, with key rotation handling. For a legacy symmetric project, Supabase recommends verifying the token with the Auth server. Choose the verifier according to the project’s signing configuration during Phase 3.
4. Map the verified subject to a server-managed profile. Enforce role and work order assignment in the service layer. Keep service role credentials on the server and restrict storage access to authorized operations.

The live verifier and Supabase client integration are pending Phase 3. No token acquisition endpoint is required in the PRAMAAN API for this proposed flow.

Supabase references

- [JWT verification](https://supabase.com/docs/guides/auth/jwts)
- [Signing keys](https://supabase.com/docs/guides/auth/signing-keys)
- [User sessions](https://supabase.com/docs/guides/auth/sessions)
- [Python password sign-in](https://supabase.com/docs/reference/python/auth-signinwithpassword)
- [JavaScript password sign-in](https://supabase.com/docs/reference/javascript/auth-signinwithpassword)
