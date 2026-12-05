# Evidence

Screenshots and saved output from the real runs. Add them here after each run so the report and the presentation can point at them.

| File to add | What it shows | Where it comes from |
|---|---|---|
| `consul-services.png` | Six services registered, each on its own machine | Consul, port 8500 |
| `proof.md` and `proof.json` | Machine count per service | `tools/proof/multi_server_proof.py` (see `docs/wams/04-multi-server-proof/`) |
| `rabbitmq-queue.png` | The event reaching `s6.notifications` | RabbitMQ, port 15672 |
| `redis-miss-hit.png` | `X-Cache: MISS` then `HIT` on the part search | Two `curl -i` calls (see report section 7.1) |
| `prometheus-targets.png` | Every target UP | Prometheus, port 9090, Status then Targets |
| `grafana-dashboard.png` | The `DriveFix - services overview` dashboard with data | Grafana, port 3000 |

Nothing here was captured yet: the multi-machine run and the first Docker run of Redis, Prometheus and Grafana are still to do.
