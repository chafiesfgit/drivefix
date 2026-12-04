# contract/openapi

One OpenAPI 3 file per service: `s1-identity.yaml` ... `s6-notification.yaml`. They define paths, methods, JSON shapes, roles and error codes.
They are the source of truth for the services, the frontend types (`npm run gen:api` in `frontend/`) and `tools/contract-check`.
Changes are additive only and are logged in [`../CHANGELOG.md`](../CHANGELOG.md). Events are described separately in [`../EVENTS.md`](../EVENTS.md).
