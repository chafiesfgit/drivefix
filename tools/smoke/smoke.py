"""End-to-end smoke test: real services, real HTTP, no mocks. Standard library only.

    python tools/smoke/smoke.py                      # services on their own ports (4001..4006)
    python tools/smoke/smoke.py --gateway http://localhost:8080   # same checks through Traefik (/s1 ... /s6)

Checks, in order: every service answers /health; a driver and a mechanic can sign in on S1; S2 and S3 list their data;
S6 accepts a notification from another service (service key) and the user reads it back; the SMS log is admin-only.
Services that are not running are reported and skipped, the others are still checked.
Exit code 0 = everything that could be checked passed.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

PORTS = {"s1": 4001, "s2": 4002, "s3": 4003, "s4": 4004, "s5": 4005, "s6": 4006}
SERVICE_KEY = "drivefix-internal-key"
PASSWORD = "Password123"
DRIVER = ("0555000002", "00000000-0000-4000-8000-000000000002")
MECHANIC = "0555000006"
ADMIN = "0555000001"


class Smoke:
    def __init__(self, gateway):
        self.gateway = gateway.rstrip("/") if gateway else None
        self.failures = 0
        self.skipped = set()

    def base(self, service):
        return f"{self.gateway}/{service}/api/v1" if self.gateway else f"http://localhost:{PORTS[service]}/api/v1"

    def root(self, service):
        return f"{self.gateway}/{service}" if self.gateway else f"http://localhost:{PORTS[service]}"

    def call(self, service, method, path, body=None, token=None, key=False, root=False):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if key:
            headers["X-Service-Key"] = SERVICE_KEY
        data = json.dumps(body).encode() if body is not None else None
        url = (self.root(service) if root else self.base(service)) + path
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                raw = response.read()
                return response.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                return error.code, json.loads(raw) if raw else None
            except ValueError:
                return error.code, None

    def check(self, label, ok, detail=""):
        print(("  ok    " if ok else "  FAIL  ") + label + (f"  ({detail})" if detail and not ok else ""))
        if not ok:
            self.failures += 1
        return ok

    def login(self, phone):
        status, body = self.call("s1", "POST", "/auth/login", {"phone": phone, "password": PASSWORD})
        return (body or {}).get("token") if status == 200 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gateway", help="gateway base URL, for example http://localhost:8080")
    args = parser.parse_args()
    s = Smoke(args.gateway)

    print("health")
    for name in PORTS:
        try:
            status, _ = s.call(name, "GET", "/health", root=True)
            s.check(f"{name} /health", status == 200, status)
        except OSError:
            s.skipped.add(name)
            print(f"  skip  {name} is not running")

    driver = mechanic = admin = None
    if "s1" not in s.skipped:
        print("s1 identity")
        driver, mechanic, admin = s.login(DRIVER[0]), s.login(MECHANIC), s.login(ADMIN)
        s.check("driver signs in", bool(driver))
        s.check("mechanic signs in", bool(mechanic))
        s.check("admin signs in", bool(admin))
        status, _ = s.call("s1", "POST", "/auth/login", {"phone": DRIVER[0], "password": "wrong-password"})
        s.check("wrong password is refused", status in (400, 401, 403), status)

    if "s2" not in s.skipped:
        print("s2 parts")
        status, body = s.call("s2", "GET", "/parts")
        s.check("parts catalogue is public and paged", status == 200 and "items" in (body or {}), status)

    if "s3" not in s.skipped:
        print("s3 mechanic")
        status, body = s.call("s3", "GET", "/mechanics")
        s.check("mechanics catalogue is public and paged", status == 200 and "items" in (body or {}), status)
        status, _ = s.call("s3", "GET", "/bookings")
        s.check("bookings need a token", status == 401, status)

    if "s6" not in s.skipped:
        print("s6 notification")
        status, _ = s.call("s6", "POST", "/notifications", {"userId": DRIVER[1], "type": "PAYMENT_PAID", "variables": {"amount": 100}})
        s.check("creating a notification needs the service key", status in (401, 403), status)
        status, created = s.call("s6", "POST", "/notifications",
                                 {"userId": DRIVER[1], "type": "PAYMENT_PAID", "variables": {"amount": 100}}, key=True)
        s.check("another service creates a notification", status in (200, 201), status)
        if driver:
            status, body = s.call("s6", "GET", "/notifications?unread=true", token=driver)
            ids = [n.get("id") for n in (body or {}).get("items", [])]
            s.check("the driver reads it back", status == 200 and (created or {}).get("id") in ids, status)
        if mechanic:
            status, _ = s.call("s6", "GET", "/admin/sms-log", token=mechanic)
            s.check("SMS log is refused to a mechanic", status == 403, status)
        if admin:
            status, _ = s.call("s6", "GET", "/admin/sms-log", token=admin)
            s.check("SMS log is open to an admin", status == 200, status)

    print()
    print("FAILED: %d" % s.failures if s.failures else "ALL CHECKS PASSED")
    return 1 if s.failures else 0


if __name__ == "__main__":
    sys.exit(main())
