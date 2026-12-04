# Part 3 - Service boundaries and database per service

## Where do you cut?

Cut along **business capabilities**, the things the business does, not along technical layers.
"Orders" and "Bookings" are capabilities; "the controllers" and "the models" are layers. A good service answers one family of questions
and changes for one family of reasons. DriveFix: identity, parts, mechanics, towing, payment, notification.

Check each cut with two questions: *if this rule changes, how many services change?* (ideally one) and
*can this service answer most of its questions alone?* (ideally yes).

## Database per service

Each service has its **own database that only it reads and writes**. Why: if S2 could read S3's tables, a column rename in S3
would break S2, and the services would be a monolith in disguise.

How do you then get data you do not own? Two ways:

1. **Ask the owner** over its API (`GET /users/{id}/public` on S1).
2. **Keep a copy of what you need** at the moment it matters (a *snapshot*).

## Snapshots

An order must keep the price it was bought at, even if the supplier changes the price tomorrow. A booking must keep
the driver's name even if the driver renames themselves. So the row stores a **copy**:

| Row | Copied at creation |
|---|---|
| Booking (S3) | service name, price, duration, driver name and phone |
| OrderItem (S2) | part name, unit price |

Copying is not a mistake; it is how history stays true.

## Ids, not joins

A booking stores `driver_id` (a UUID) but there is no foreign key to S1's table, because that table is not in this database.
The id is only a reference you can resolve through S1 when you need to.

## In DriveFix

* `services/s3-mechanic/mechanics/models.py` (`Booking` with the snapshot columns).
* `services/s2-parts/parts/models.py` (`OrderItem`).
* One database server, six databases: `infra/postgres/init-databases.sql`. Locally without Docker each service uses its own SQLite file when `DATABASE_URL` is empty.
