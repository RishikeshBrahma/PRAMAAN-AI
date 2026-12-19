# Authentication design

## Supabase mode

The API verifies Supabase access tokens with the configured project JWKS. It accepts ES256 and RS256 signing keys, checks issuer, audience, expiry and required claims, and requires the Supabase `authenticated` role. The verified subject identifies a server managed application profile. Application roles and assignment ownership come from PostgreSQL. A missing profile receives 403.

The configured project exposes an ES256 key. Legacy HS256 tokens are rejected. If a project uses symmetric signing, Supabase recommends verifying access tokens with its Auth server. Add that verifier explicitly before using such a project.

React signs in through the Supabase Auth client using the project URL and publishable key. Redirect based sign-in uses the configured PKCE flow. Send the current session access token in `Authorization: Bearer <token>` and refresh through Supabase as needed.

The Streamlit console accepts a user access token for testing or uses Supabase password sign-in with the publishable key. It keeps session tokens in that user’s Streamlit session state, refreshes once on a 401 when a refresh token is available, and clears state on logout. Logout does not revoke an issued token. Do not retain passwords or log tokens. The service role key remains on the backend.

## Local mock mode

For isolated tests, `AUTH_MODE=mock` requires `PERSISTENCE_MODE=memory` and a local or test environment. From `backend`, run `python -m app.dev_tokens init` to create a local secret when `.env` is absent. If the file exists, set a random `MOCK_JWT_SECRET` of at least 32 characters. The utility accepts `admin`, `supervisor`, `worker`, `expert`, `other-worker` and `other-supervisor`. Capture its output in a variable for API requests.

Mock tokens are signed locally for one hour and map to synthetic profiles. Memory state resets on restart. The token utility refuses to issue tokens in Supabase mode.

## References

- [Supabase JWT verification](https://supabase.com/docs/guides/auth/jwts)
- [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys)
- [Supabase user sessions](https://supabase.com/docs/guides/auth/sessions)
- [Python password sign-in](https://supabase.com/docs/reference/python/auth-signinwithpassword)
- [JavaScript password sign-in](https://supabase.com/docs/reference/javascript/auth-signinwithpassword)
