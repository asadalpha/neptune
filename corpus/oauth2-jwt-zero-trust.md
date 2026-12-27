# OAuth 2.1, JWT Tokens, and Zero-Trust Authentication

## Authorization Code Flow with PKCE
OAuth 2.1 deprecates the Implicit and Resource Owner Password grants in favor of the Authorization Code flow paired with **PKCE (Proof Key for Code Exchange, RFC 7636)** for both public SPAs and confidential backend clients.
1. Client generates a high-entropy `code_verifier` (43–128 characters) and sends its SHA-256 `code_challenge` (`S256`) on `/authorize`.
2. Authorization server returns an authorization `code` via redirect.
3. Client exchanges `code` + raw `code_verifier` at `/oauth/token`; the server verifies `SHA256(code_verifier) == code_challenge` before issuing tokens.

## Short-Lived JWTs and JWKS Key Rotation
Access tokens use **EdDSA (Ed25519)** or **RS256** signed JWTs with a strict `5–15 minute` lifetime (`exp` claim). Resource servers verify signatures locally against cached public keys fetched from `/.well-known/jwks.json` using the `kid` header.
- **Key Rotation:** New signing keys are published to the JWKS endpoint at least 24 hours before activation so edge caches refresh without validation failures.
- **Audience & Issuer Checks:** Validators must enforce exact `iss` and `aud` matches and reject `alg: none` or symmetric `HS256` downgrade attacks.

## Refresh Token Rotation and Reuse Detection
Refresh tokens are opaque single-use credentials bound to a token family ID. Each refresh issues a new refresh token and invalidates the previous one. If a previously rotated refresh token is replayed, the server assumes theft, revokes the entire token family immediately, and forces re-authentication.

## Service-to-Service mTLS
Internal microservice meshes (Istio, Linkerd) enforce **mutual TLS (mTLS)** with short-lived SPIFFE X.509 workload identities (`spiffe://cluster.local/ns/<ns>/sa/<sa>`) rotated every 1–24 hours.
