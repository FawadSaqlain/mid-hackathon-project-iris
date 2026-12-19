# IRIS Authentication Architecture

## Trust boundaries

- Supabase Auth is the identity provider; Django remains the session and authorization authority.
- Django validates Supabase JWT signatures against the project's JWKS and checks issuer, audience, expiry, subject, and the configured clock leeway.
- A `SupabaseIdentity` row maps the Supabase UUID to a local Django user. The browser never supplies a trusted user ID.
- The middleware validates the server-side session on protected application requests. Access and refresh tokens are stored in the database-backed Django session, not browser JavaScript.
- `Investigation.owner` is nullable for legacy data. Existing records remain unassigned until an operator explicitly assigns them with `assign_investigation_owner`.
- Investigation views, assistant pages, chat APIs, conversation history, and RAG vector queries all apply authenticated-user/investigation filters. An unauthorized investigation resolves as 404.

## Signup and login

IRIS currently uses email/password signup and login. The project owner selected a minimal flow: Supabase email confirmation must be disabled and self-service password recovery is not included. This means signup does not verify control of the supplied email address; administrators handle forgotten-password recovery through Supabase.

Only the Supabase public anon/publishable key may be configured for authentication. Never put a Supabase service-role key, Groq key, embedding-provider token, Django secret, or database credential in templates or static files.

## Session lifecycle

The Supabase middleware checks the token on each protected request, refreshes an expiring token when possible, and clears invalid sessions. Django session cookies are HttpOnly and SameSite=Lax; Secure cookies are enabled outside debug mode. Django CSRF protection remains active for POST endpoints.

## Operational requirements

Configure the required `DJANGO_SECRET_KEY`, `DATABASE_URL`, Supabase Auth URL/anon key, and Supabase Storage credentials through private local or deployment environment settings. The complete variable list and setup are in [README.md](../iris_project/README.md) and [DEPLOYMENT_GUIDE.md](./DEPLOYMENT_GUIDE.md).

Before deploying, verify the production hostname, HTTPS proxy headers, secure cookie behavior, Supabase JWT issuer/JWKS reachability, and session refresh behavior against the intended Supabase project. No production deployment has been performed as part of this implementation.
