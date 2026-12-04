# Part 9 - Security between services

## Two questions

* **Authentication**: who are you? (S1 answers at login.)
* **Authorization**: what may you do? (every service decides for its own data.)

## JWT, verified locally

After login S1 returns a **JWT** (JSON Web Token): three base64 parts `header.payload.signature`. The payload holds claims such as
`sub` (user id), `role` (`DRIVER`, `MECHANIC`, `ADMIN`, ...) and `approved`. The signature proves S1 issued it and nobody edited it.

All services share `JWT_SECRET` (HS256). So S3 verifies the signature **itself, without calling S1**. Benefits: no network call per request,
S3 keeps working if S1 is down. Cost: a token stays valid until it expires (24 h); S1 offers `POST /auth/refresh` to re-read the current role and approval.

HS256 (shared secret) is simple but every service could forge tokens. A production design would use RS256: S1 signs with a private key, the others verify with a public key.

## Service key

Some endpoints are for other services only (`POST /notifications`, `POST /sms`, `/internal/payments/...`). They need the header `X-Service-Key: <SERVICE_KEY>`.
It says "this call comes from one of us", not "from a user".

## Roles

Each endpoint states which roles may call it; the decorator `require_role` / `require_service_key` enforces it. Examples: only `DRIVER` creates a booking;
only an **approved** `MECHANIC` edits services; only `ADMIN` reads the SMS log.

## OTP

Sign-up and reset codes are random and printed in the S1 window. `OTP_FIXED_CODE` must never be set. Codes are sent over a direct call to S6, never as an event.

## Not covered (be honest)

No TLS between services, no secrets manager, no rate limiting, same secret everywhere. Fine for a project, not for production.

## In DriveFix

* `services/s3-mechanic/common/auth.py` (local JWT check, roles, service key).
* `contract/.env.example` (shared `JWT_SECRET`, `SERVICE_KEY`).
