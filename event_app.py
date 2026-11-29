"""End-to-end, deterministic multi-agent event planning service."""
import json
import logging
import uuid
import time
import os
import sqlite3
import threading
from queue import Queue
from app.persistence import build_store, build_queue
from pathlib import Path
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from otel_app.bootstrap import configure
from opentelemetry import metrics
from opentelemetry.propagate import extract
from opentelemetry.trace import SpanKind

log = logging.getLogger("event-management")
tracer = configure("event-management-orchestrator")
meter = metrics.get_meter("event-management")
requests_total = meter.create_counter("event_http_requests_total", unit="{request}")
agent_total = meter.create_counter("event_agent_runs_total", unit="{run}")
agent_errors = meter.create_counter("event_agent_errors_total", unit="{error}")
workflow_duration = meter.create_histogram("event_workflow_duration_ms", unit="ms")
agent_duration = meter.create_histogram("event_agent_duration_ms", unit="ms")
WEB = Path(__file__).with_name("web")
UI = WEB.joinpath("index.html").read_text()
RUM = WEB / "rum.js"  # bundled from web/rum-source.js by the Dockerfile's browser stage

@dataclass
class EventRequest:
    name: str
    city: str
    date: str
    attendees: int
    budget: float

DB_PATH = os.getenv("EVENT_DB_PATH", "events.db")
store = build_store()
durable_queue = build_queue()
events_lock = threading.Lock()
actions = Queue()

def db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE, payload TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)")
    return connection

def save_event(event_id, key, payload):
    if not isinstance(store, type(None)):
        try:
            store.save(event_id, key, payload)
            return
        except NotImplementedError:
            pass
    with events_lock, db() as connection:
        connection.execute("INSERT INTO events VALUES (?, ?, ?, ?, datetime('now'))", (event_id, key, json.dumps(payload), "planned"))
        connection.commit()

def find_event(key):
    if not isinstance(store, type(None)):
        try:
            return store.get_by_idempotency_key(key)
        except NotImplementedError:
            pass
    with events_lock, db() as connection:
        row = connection.execute("SELECT payload FROM events WHERE idempotency_key = ?", (key,)).fetchone()
        return json.loads(row["payload"]) if row else None

def action_worker():
    while True:
        event_id, result = actions.get()
        with tracer.start_as_current_span("event.external_actions") as span:
            span.set_attribute("event.id", event_id)
            log.info("external actions completed event_id=%s", event_id)
        actions.task_done()

threading.Thread(target=action_worker, daemon=True, name="event-action-worker").start()

class EventAgent:
    name = "agent"
    def run(self, request: EventRequest, context: dict) -> dict:
        with tracer.start_as_current_span(f"agent.{self.name}") as span:
            started = time.perf_counter()
            span.set_attribute("agent.name", self.name)
            span.set_attribute("event.name", request.name)
            try:
                result = self.decide(request, context)
            except Exception:
                agent_errors.add(1, {"agent": self.name})
                raise
            agent_duration.record((time.perf_counter() - started) * 1000, {"agent": self.name})
            agent_total.add(1, {"agent": self.name, "status": "success"})
            span.set_attribute("agent.decision", "completed")
            return result
    def decide(self, request, context):
        raise NotImplementedError

class PlanningAgent(EventAgent):
    name = "planning"
    def decide(self, request, context):
        return {"event_id": context["event_id"], "theme": "community and innovation", "status": "planned"}

class VenueAgent(EventAgent):
    name = "venue"
    def decide(self, request, context):
        venue = "Harbor Convention Center" if request.attendees > 150 else "Riverside Studio"
        return {"venue": venue, "city": request.city, "capacity": max(request.attendees, 200)}

class ScheduleAgent(EventAgent):
    name = "schedule"
    def decide(self, request, context):
        return {"date": request.date, "sessions": ["registration", "keynote", "breakout workshops", "closing"]}

class RegistrationAgent(EventAgent):
    name = "registration"
    def decide(self, request, context):
        return {"registration_url": f"https://events.example.test/{context['event_id']}", "ticket_limit": request.attendees}

class NotificationAgent(EventAgent):
    name = "notification"
    def decide(self, request, context):
        return {"notifications": ["organizer confirmation", "attendee announcement", "calendar invitation"]}

class BudgetAgent(EventAgent):
    name = "budget"
    def decide(self, request, context):
        return {"currency": "USD", "venue": request.budget * .4, "catering": request.budget * .3, "operations": request.budget * .2, "contingency": request.budget * .1}

class CateringAgent(EventAgent):
    name = "catering"
    def decide(self, request, context):
        return {"portions": request.attendees, "allocation": context["budget"]["catering"], "dietary_requirements": "Organizer collection required"}

class AccessibilityAgent(EventAgent):
    name = "accessibility"
    def decide(self, request, context):
        return {"checklist": ["Step-free access", "Live captions", "Quiet room"], "status": "venue verification required"}

class RiskAgent(EventAgent):
    name = "risk"
    def decide(self, request, context):
        return {"contingency": context["budget"]["contingency"], "checklist": ["Emergency exits", "Supplier cancellation terms", "First aid"]}

class EventOrchestrator:
    agents = [PlanningAgent(), BudgetAgent(), VenueAgent(), CateringAgent(),
              AccessibilityAgent(), RiskAgent(), ScheduleAgent(), RegistrationAgent(), NotificationAgent()]
    def create_event(self, request: EventRequest):
        with tracer.start_as_current_span("event.create") as span:
            started = time.perf_counter()
            span.set_attribute("event.attendees", request.attendees)
            span.set_attribute("event.budget", request.budget)
            context = {"event_id": str(uuid.uuid4())}
            result = {"request": asdict(request), "event_id": context["event_id"]}
            for agent in self.agents:
                result[agent.name] = agent.run(request, context)
                context[agent.name] = result[agent.name]
            workflow_duration.record((time.perf_counter() - started) * 1000, {"status": "success"})
            log.info("event plan created event_id=%s", context["event_id"])
            return result

orchestrator = EventOrchestrator()

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body):
        trace.get_current_span().set_attribute("http.response.status_code", code)
        payload = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
    def do_GET(self):
        if self.path == "/health": self._send(200, {"status": "ok"})
        elif self.path in ("/", "/index.html"):
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(UI.encode())
        elif self.path == "/rum.js" and RUM.is_file():
            self.send_response(200); self.send_header("Content-Type", "text/javascript"); self.end_headers(); self.wfile.write(RUM.read_bytes())
        else: self._send(404, {"error": "not found"})
    def do_POST(self):
        if self.path != "/events": self._send(404, {"error": "not found"}); return
        with tracer.start_as_current_span("POST /events", context=extract(dict(self.headers)), kind=SpanKind.SERVER):
            self.handle_event()

    def handle_event(self):
        try:
            expected_token = os.getenv("EVENT_API_TOKEN")
            if expected_token and self.headers.get("Authorization") != f"Bearer {expected_token}":
                self._send(401, {"error": "unauthorized"}); return
            requests_total.add(1, {"route": "/events", "method": "POST"})
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384: raise ValueError("Request body must be between 1 and 16384 bytes")
            data = json.loads(self.rfile.read(length))
            key = self.headers.get("Idempotency-Key")
            if not key or len(key) > 128: raise ValueError("Idempotency-Key header is required and must be <= 128 characters")
            existing = find_event(key)
            if existing:
                self._send(200, existing); return
            request = EventRequest(data["name"], data["city"], data["date"], int(data["attendees"]), float(data["budget"]))
            from datetime import date
            date.fromisoformat(request.date)
            if request.attendees <= 0 or request.budget <= 0: raise ValueError("Attendees and budget must be positive")
            result = orchestrator.create_event(request)
            save_event(result["event_id"], key, result)
            if durable_queue:
                durable_queue.publish(result["event_id"], result)
            else:
                actions.put((result["event_id"], result))
            self._send(201, result)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            self._send(400, {"error": str(error)})
        except Exception as error:
            trace.get_current_span().record_exception(error); trace.get_current_span().set_status(Status(StatusCode.ERROR)); self._send(500, {"error": "internal error"})

    def log_message(self, format, *args):
        log.info("http %s", format % args)

if __name__ == "__main__":
    db().close()
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    log.info("event management service listening on port 8000")
    server.serve_forever()
