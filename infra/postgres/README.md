# infra/postgres

`init-databases.sql` creates the six databases (`identity_db`, `parts_db`, `mechanic_db`, `towing_db`,
`payment_db`, `notification_db`) the first time the container starts. Each service gets its own database and its
own `DATABASE_URL`; no service reads another service's tables, it asks the owner through its API or an event.
