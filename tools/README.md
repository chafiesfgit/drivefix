# tools

| Folder | Purpose |
|---|---|
| `contract-check/` | Compares one running service with the OpenAPI contract (`.\check.ps1 -Service s3`). Run before a pull request. |
| `smoke/` | End-to-end check of all running services, directly or through the gateway. |
| `proof/` | `multi_server_proof.py`: asks Consul and the gateway which machine runs each service and counts the distinct machines. |
| `ai-skills/` | Optional editor helpers used while building the frontend. Not needed to run DriveFix. |
