"""Locust scenarios: customers' phones and busy counters at the demo branch.

Run against the Docker Compose stack (through nginx, like real users):

    uv run locust -f locustfile.py --headless --host http://localhost:8080 -u 500 -r 50 -t 2m

- Customer: joins the queue once, then every 1 to 3 seconds looks at its ticket (most often),
  the service list or the display data, like a phone that reloads or reconnects.
- Staff (2 users, the seeded accounts): call the next customer, serve and complete, over and
  over, so the queue keeps moving and every call sends real-time events.
"""

import os
import random
from itertools import count

from locust import FastHttpUser, between, constant, task

API = "/api/v1"
SLUG = os.environ.get("DAWRI_BRANCH", "demo")
STAFF_EMAILS = ("staff1@dawri.test", "staff2@dawri.test")
STAFF_PASSWORD = os.environ.get("SEED_STAFF_PASSWORD", "DawriStaff-2026")

_staff_numbers = count()


class Customer(FastHttpUser):
    wait_time = between(1, 3)

    ticket_id: int | None = None
    headers: dict[str, str]

    def on_start(self) -> None:
        services = self.client.get(
            f"{API}/branches/{SLUG}/services", name="GET /branches/[slug]/services"
        ).json()
        open_ids = [s["id"] for s in services if s["is_open"]]
        with self.client.post(
            f"{API}/branches/{SLUG}/tickets",
            json={"service_id": random.choice(open_ids)},
            name="POST /branches/[slug]/tickets",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"join returned {response.status_code}")
                return
            body = response.json()
        self.ticket_id = body["ticket"]["id"]
        self.headers = {"X-Ticket-Token": body["token"]}

    @task(6)
    def view_ticket(self) -> None:
        if self.ticket_id is not None:
            self.client.get(
                f"{API}/tickets/{self.ticket_id}", headers=self.headers, name="GET /tickets/[id]"
            )

    @task(2)
    def view_services(self) -> None:
        self.client.get(f"{API}/branches/{SLUG}/services", name="GET /branches/[slug]/services")

    @task(1)
    def view_display(self) -> None:
        self.client.get(f"{API}/branches/{SLUG}/display", name="GET /branches/[slug]/display")


class Staff(FastHttpUser):
    fixed_count = len(STAFF_EMAILS)
    wait_time = constant(2)

    headers: dict[str, str]

    def on_start(self) -> None:
        number = next(_staff_numbers) % len(STAFF_EMAILS)
        token = self.client.post(
            f"{API}/auth/login",
            json={"email": STAFF_EMAILS[number], "password": STAFF_PASSWORD},
            name="POST /auth/login",
        ).json()["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}
        counters = self.client.get(
            f"{API}/staff/branch", headers=self.headers, name="GET /staff/branch"
        ).json()["counters"]
        with self.client.post(
            f"{API}/staff/sessions",
            json={"counter_id": counters[number]["id"]},
            headers=self.headers,
            name="POST /staff/sessions",
            catch_response=True,
        ) as response:
            if response.status_code == 409:  # still open from an earlier run
                response.success()

    @task
    def serve_next_customer(self) -> None:
        ticket = self.client.post(
            f"{API}/staff/call-next", headers=self.headers, name="POST /staff/call-next"
        ).json()["ticket"]
        if ticket is None:
            return
        for action in ("serve", "complete"):
            self.client.post(
                f"{API}/staff/tickets/{ticket['id']}/{action}",
                headers=self.headers,
                name=f"POST /staff/tickets/[id]/{action}",
            )
