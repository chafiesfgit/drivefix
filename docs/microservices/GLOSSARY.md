# Glossary (A to Z)

Short definitions. The number says which part explains it in full.

| Term | Meaning |
|---|---|
| **ack (acknowledgement)** | A consumer telling the broker "I finished this message, delete it". Without it the broker redelivers. (7) |
| **AMQP** | The protocol RabbitMQ speaks. (7) |
| **API** | The list of requests a server understands (paths, methods, JSON). (1) |
| **API gateway** | One server in front of all services; clients talk only to it. (5) |
| **asynchronous** | Send and move on without waiting for the answer. (4) |
| **at least once** | Delivery guarantee: a message arrives one or more times, never zero. Consumers must tolerate duplicates. (7) |
| **authentication / authorization** | Who you are / what you may do. (9) |
| **binding** | A rule linking an exchange to a queue ("send `booking.*` here"). (7) |
| **body** | The data part of an HTTP request or response, here JSON. (1) |
| **broker** | A server that receives messages and delivers them to consumers (RabbitMQ). (7) |
| **choreography** | A saga with no director: each service reacts to events. (8) |
| **circuit breaker** | Stop calling a failing service for a while and fail fast. Not implemented. (10) |
| **client** | The program that asks (the browser app). (1) |
| **compensating action** | A new action that undoes a committed step in a saga. (8) |
| **consumer** | A program that reads messages from a queue. (7) |
| **container / image** | A packaged program with its dependencies / the recipe it runs from. (11) |
| **contract** | The written agreement of the API (`contract/`). (1) |
| **CORS** | Browser rule about which website origin may call an API; set by `CORS_ORIGIN`. (5) |
| **coupling (tight, loose)** | How much one service depends on another being up and unchanged. (2) |
| **database per service** | Each service owns its database; nobody else touches it. (3) |
| **dead-letter queue (DLQ)** | Parking queue for messages that could not be handled. (7) |
| **discovery** | Finding a service's address by name. (6) |
| **Docker / Compose** | Tool that runs containers / starts several from one file. (11) |
| **entry point** | A port Traefik listens on. (5) |
| **envelope** | The common outer shape of every event. (7) |
| **event** | A message announcing that something already happened (`booking.confirmed`). (4) |
| **eventual consistency** | Services may disagree briefly but converge. (8) |
| **exchange** | The sorting desk of RabbitMQ; producers publish to it. (7) |
| **fallback** | Plan B when plan A fails. (10) |
| **gunicorn** | Production web server for Python apps. (11) |
| **health check** | A URL (`/health`) the platform calls to see if an instance is alive. (6) |
| **HTTP** | Standard request/response format between clients and servers. (1) |
| **idempotent** | Doing it twice has the same effect as once. (7) |
| **JSON** | Text format for data: `{"a":1}`. (1) |
| **JWT** | Signed token carrying user id and role, verifiable without calling S1. (9) |
| **load balancing** | Spreading requests over several instances. (5) |
| **message** | A packet of data sent through a broker. (7) |
| **microservice** | A small program owning one business capability and its data. (2) |
| **middleware** | A step applied to a request before it reaches the target (Traefik strip-prefix). (5) |
| **monolith** | One program, one database, one deployment. (2) |
| **orchestration** | A saga where one service directs the steps. (8) |
| **OTP** | One-time password, the random sign-up or reset code. (9) |
| **prefetch** | Max unacknowledged messages a consumer holds. (7) |
| **producer / publisher** | A program that sends messages. (7) |
| **provider (Traefik)** | The source Traefik reads its routes from (Consul). (5) |
| **queue** | A line of messages waiting for a consumer. (7) |
| **RabbitMQ** | The message broker used here. (7) |
| **registry** | Database of running services and their health (Consul). (6) |
| **REST** | Style of HTTP APIs: nouns in paths, verbs as methods. (1) |
| **reverse proxy** | Server in front of servers that forwards requests. (5) |
| **role** | A user's category (`DRIVER`, `MECHANIC`, ...) deciding permissions. (9) |
| **router (Traefik)** | A rule that matches requests, such as `PathPrefix(/s3)`. (5) |
| **routing key** | The label on a message used by the exchange. (7) |
| **saga** | A business process made of local steps with compensations. (8) |
| **service key** | Shared header `X-Service-Key` proving a call comes from another service. (9) |
| **snapshot** | A copy of data stored at the time it mattered (price, name). (3) |
| **status code** | Number in a response: 200, 201, 400, 401, 403, 404, 409, 503. (1) |
| **synchronous** | Call and wait for the answer. (4) |
| **tag (Consul)** | Free text on a registration; Traefik reads route rules from it. (5, 6) |
| **timeout** | Maximum time to wait for another service. (10) |
| **topic exchange** | Exchange that routes by pattern on the routing key. (7) |
| **Traefik** | The gateway used here. (5) |
| **worker** | A separate process that does background work (S6 event consumer). (7) |
