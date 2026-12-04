# Part 2 - Monolith and microservices

## Monolith

One program, one codebase, one database, deployed as one unit. Everything is a function call inside the same process.

Good: simple to build, test and run; transactions are easy (one database); fast calls.
Bad when it grows: one bug can stop everything; any change redeploys everything; a big team trips over itself; you cannot scale
only the busy part; one technology for all.

## Microservices

The system is split into **small programs, each owning one business capability**, each with its own database, talking over the network.

Good: teams work and deploy independently (DriveFix: each teammate owns a service); a failure stays local; each part scales alone;
a service may use a different technology.
Bad (the honest part): the network fails and is slow; data is spread out so a "transaction" across services is hard (Part 8);
many more things to run, secure and watch; testing the whole needs the whole running.

## When NOT to use them

A small team with one product and no scaling pain should start with a monolith. DriveFix uses six services because it is a
**university project about microservices** with six owners, which is exactly the situation the style serves: independent
ownership and a shared contract.

## Coupling

* **Tight coupling**: A cannot work unless B is running right now and has not changed. Example: S3 calls S6 over HTTP and fails the booking if S6 is down.
* **Loose coupling**: A and B only share a stable contract. Example: S3 publishes `booking.confirmed`; S6 may be late or down and nothing breaks.

The course goal is **loose coupling**. Everything in Parts 3 to 10 is a tool to get it.

## In DriveFix

| Monolith habit | DriveFix replacement |
|---|---|
| One database | Six databases (`infra/postgres/init-databases.sql`) |
| Function call | HTTP API (`contract/openapi`) or event (`contract/EVENTS.md`) |
| One address | Gateway on `:8080` |
| Fixed addresses | Consul registry |
