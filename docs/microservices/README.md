# Microservices course, applied to DriveFix

A step-by-step course for a reader who knows basic programming but not software-architecture vocabulary.
Every term is explained from zero the first time it appears, and every part ends with "In DriveFix", pointing at the real file.
Only the backend is covered. The frontend is the client and does not change.

| # | Part | Question it answers |
|---|---|---|
| - | [Glossary](GLOSSARY.md) | What does this word mean? (A to Z) |
| 0 | [Big picture and the life of one request](00-big-picture.md) | What happens between a click and the answer? |
| 1 | [Client, server, HTTP and REST](01-client-server-http.md) | What is an API and why JSON over HTTP? |
| 2 | [Monolith and microservices](02-monolith-vs-microservices.md) | Why split a system, and what does it cost? |
| 3 | [Service boundaries and database per service](03-boundaries-and-data.md) | Who owns which data? |
| 4 | [Synchronous and asynchronous communication](04-sync-and-async.md) | When to call, when to announce? |
| 5 | [API gateway](05-api-gateway.md) | Why one door for the frontend? |
| 6 | [Service registry and discovery](06-service-registry.md) | How does a service find another one? |
| 7 | [Microservices in depth: the broker](07-message-broker.md) | How do RabbitMQ events really work? |
| 8 | [Data consistency and sagas](08-consistency-and-sagas.md) | What if step 3 of 5 fails? |
| 9 | [Security between services](09-security.md) | Who is allowed to call whom? |
| 10 | [Resilience](10-resilience.md) | What if a service is down or slow? |
| 11 | [Deployment: containers and several servers](11-deployment.md) | How do the six services run together? |
| 12 | [Testing and observability](12-testing-and-observability.md) | How do we know it works? |
| 13 | [Course versus DriveFix](13-comparison-table.md) | What is done, what is partial, what is missing? |
| 14 | [What changed in the repository](14-change-plan.md) | Which commit did what? |
| 15 | [Cache and monitoring](15-cache-and-monitoring.md) | How do we make it faster, and see how it behaves? |

Read in order. Parts 0 to 4 are the foundation, 5 to 7 are the three tools the course asks for
(Traefik, Consul, RabbitMQ), 8 to 12 are what makes it safe to run.
