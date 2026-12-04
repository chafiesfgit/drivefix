# contract/seed

Shared demo data, one JSON file per service (`s1-identity.json` ... `s6-notification.json`). The ids match across files
(for example the driver `00000000-0000-4000-8000-000000000002` appears in S1, S2, S3, S5 and S6), so the services show a consistent world.
Each service has a `seed` management command that loads its own file. All demo accounts use the password in `s1-identity.json`.
