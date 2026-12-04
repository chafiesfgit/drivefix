# Part 1 - Client, server, HTTP and REST

## Client and server, from zero

Two programs talk when one **asks** (client) and the other **answers** (server). A browser asking a website for a page is the
classic case. The two can be on the same computer (`localhost`) or on different ones. To reach a server you need an
**address** (a host like `localhost` or `192.168.1.20`) and a **port**, a number that picks one program on that host
(`4003`). Together: `http://localhost:4003`.

## HTTP

HTTP is the agreed format of a question and an answer, so any client can talk to any server. It was designed for the web
and became the default language between programs too.

```
POST /api/v1/bookings HTTP/1.1            <- method, path
Host: localhost:4003
Authorization: Bearer eyJhbGciOi...        <- headers: extra information
Content-Type: application/json

{"mechanicId":"...","serviceId":"...","date":"2026-12-10","startTime":"10:00"}     <- body
```

Answer:

```
HTTP/1.1 201 Created
Content-Type: application/json

{"id":"...","status":"PENDING", ...}
```

**Why HTTP and not something else?** Every language has an HTTP library, every browser speaks it, it passes through
firewalls, and you can test it with a browser or `curl`. The price: it is text, so slower than binary protocols; and the caller
must wait for the answer.

## JSON

The text format of the body: `{"name":"value","list":[1,2]}`. Readable by humans, parsable by every language.

## REST

REST is a style for designing HTTP APIs: **nouns in the path, verbs in the method**.
`GET /bookings` lists, `POST /bookings` creates, `PATCH /bookings/{id}/status` changes one, `DELETE` removes.
Errors use status codes, not a 200 with "error" inside. DriveFix adds one shared error body:

```json
{"error": {"code": "SLOT_TAKEN", "message": "This slot was just booked", "field": null}}
```

The frontend reads `error.code` to decide what to show, so **every service must use this shape**.

## The contract

If six services and a frontend each invent their own paths and fields, nothing fits together. So the team writes the API
first, in OpenAPI files, and every side follows it. In DriveFix that is `contract/openapi/s1-identity.yaml` ... `s6-notification.yaml`.
The rule: changes are **additive only** (add a field or endpoint, never rename or remove) and are logged in `contract/CHANGELOG.md`.

## In DriveFix

* Shared helpers that produce the error body and paged lists: `services/s3-mechanic/common/errors.py`, `common/http.py`.
* Pages: `{ "items": [...], "page": 1, "pageSize": 20, "total": 134 }`.
* Try it: `curl http://localhost:4003/health` returns `{"status":"ok"}`.
