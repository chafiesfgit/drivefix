"""Evidence for the multi-server deployment: which service runs on which machine, and is it healthy and routed?

    python tools/proof/multi_server_proof.py --consul http://PLATFORM_IP:8500 --gateway http://PLATFORM_IP:8080 [--out proof.md] [--json proof.json]

It asks Consul (registry) for every registered instance and its health, calls each service through Traefik (gateway),
and prints a table plus the number of DISTINCT machines. Put the output (and screenshots of the Consul and Traefik
dashboards) in the technical report as the proof. Standard library only.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

SERVICES = ["s1-identity", "s2-parts", "s3-mechanic", "s4-towing", "s5-payment", "s6-notification"]
PREFIX = {"s1-identity": "s1", "s2-parts": "s2", "s3-mechanic": "s3", "s4-towing": "s4", "s5-payment": "s5", "s6-notification": "s6"}


def get_json(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())


def status_of(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


def summarize(instances_by_service, gateway_status):
    """instances_by_service: {name: [{'address','port','passing'}]}; gateway_status: {name: http status or None}.
    Returns rows plus the set of distinct addresses (machines)."""
    rows, machines = [], set()
    for name in SERVICES:
        found = instances_by_service.get(name, [])
        for inst in found:
            machines.add(inst["address"])
        rows.append({
            "service": name,
            "instances": [f"{i['address']}:{i['port']}" for i in found],
            "healthy": sum(1 for i in found if i["passing"]),
            "gateway": gateway_status.get(name),
        })
    return rows, machines


def collect(consul, gateway):
    instances = {}
    for name in SERVICES:
        entries = get_json(f"{consul}/v1/health/service/{name}")
        instances[name] = [
            {
                "address": e["Service"]["Address"] or e["Node"]["Address"],
                "port": e["Service"]["Port"],
                "passing": all(c["Status"] == "passing" for c in e["Checks"]),
            }
            for e in entries
        ]
    gateway_status = {name: status_of(f"{gateway}/{PREFIX[name]}/health") for name in SERVICES}
    return instances, gateway_status


def render(rows, machines, consul, gateway):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"# Multi-server proof ({stamp})", "", f"Registry: {consul}  |  Gateway: {gateway}", "",
             "| Service | Instance(s) (machine:port) | Healthy | Through gateway |", "|---|---|---|---|"]
    for r in rows:
        shown = ", ".join(r["instances"]) or "NOT REGISTERED"
        lines.append(f"| {r['service']} | {shown} | {r['healthy']}/{len(r['instances'])} | {r['gateway']} |")
    lines += ["", f"Distinct machines hosting services: **{len(machines)}** ({', '.join(sorted(machines)) or 'none'})"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--consul", default="http://localhost:8500")
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--out")
    parser.add_argument("--json")
    args = parser.parse_args()
    try:
        instances, gateway_status = collect(args.consul.rstrip("/"), args.gateway.rstrip("/"))
    except OSError as error:
        print(f"Cannot reach Consul at {args.consul}: {error}")
        return 2
    rows, machines = summarize(instances, gateway_status)
    text = render(rows, machines, args.consul, args.gateway)
    print(text)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text + "\n")
    if args.json:
        json.dump({"rows": rows, "machines": sorted(machines)}, open(args.json, "w"), indent=2)
    ok = all(r["healthy"] >= 1 and r["gateway"] == 200 for r in rows)
    print("\nRESULT: " + ("all services registered, healthy and routed" if ok else "something is missing, see the table"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
