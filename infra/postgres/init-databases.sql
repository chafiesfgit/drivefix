-- Database per service: each service owns its own database and nobody else reads it.
-- Runs once, when the postgres container is created for the first time.
CREATE DATABASE identity_db;
CREATE DATABASE parts_db;
CREATE DATABASE mechanic_db;
CREATE DATABASE towing_db;
CREATE DATABASE payment_db;
CREATE DATABASE notification_db;
