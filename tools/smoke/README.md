# tools/smoke

End-to-end check of the **running** system: real HTTP between real services, no mocks.

```powershell
.\tools\smoke\smoke.ps1                              # services on ports 4001 to 4006
.\tools\smoke\smoke.ps1 -Gateway http://localhost:8080   # the same checks through Traefik
```

It checks that every service answers `/health`, that demo users sign in on S1, that S2 and S3 list their catalogues,
and that S6 accepts a notification from another service (service key), shows it to its user and keeps the SMS log admin-only.
A service that is not running is skipped and reported; the others are still checked. It needs the demo seed data
(password `Password123`) and the default `SERVICE_KEY`. Standard library only, no packages to install.
For the match against the OpenAPI files use [`tools/contract-check`](../contract-check/README.md).
