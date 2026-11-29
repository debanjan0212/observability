import json
import os
import tempfile
import threading
import unittest
import urllib.request
import uuid
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

class EventContractTests(unittest.TestCase):
    def test_request_contract_has_required_fields(self):
        from dataclasses import fields
        from event_app import EventRequest
        self.assertEqual([field.name for field in fields(EventRequest)], ["name", "city", "date", "attendees", "budget"])

    def test_idempotency_storage_round_trip(self):
        old = os.environ.get("EVENT_DB_PATH")
        with tempfile.NamedTemporaryFile() as file:
            os.environ["EVENT_DB_PATH"] = file.name
            import event_app
            payload = {"event_id": "e-1", "name": "test"}
            event_app.save_event("e-1", "key-1", payload)
            self.assertEqual(event_app.find_event("key-1"), payload)
        if old is None: os.environ.pop("EVENT_DB_PATH", None)
        else: os.environ["EVENT_DB_PATH"] = old

    def test_ui_request_is_accepted(self):
        import event_app
        from app.persistence import SQLiteEventStore
        self.assertIn("'Idempotency-Key':crypto.randomUUID()", event_app.UI)
        with tempfile.TemporaryDirectory() as tmp:
            rum = Path(tmp, "rum.js"); rum.write_text("export {};")
            with mock.patch.object(event_app, "store", SQLiteEventStore(os.path.join(tmp, "events.db"))), mock.patch.object(event_app, "RUM", rum):
                server = HTTPServer(("127.0.0.1", 0), event_app.Handler)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                base = f"http://127.0.0.1:{server.server_port}"
                try:
                    # Same headers and body shape as the form's fetch in web/index.html.
                    body = json.dumps({"name": "AI Summit", "city": "Seattle", "date": "2026-10-15", "attendees": 250, "budget": 50000}).encode()
                    request = urllib.request.Request(f"{base}/events", data=body, method="POST",
                                                     headers={"content-type": "application/json", "Idempotency-Key": str(uuid.uuid4())})
                    with urllib.request.urlopen(request) as response:
                        self.assertEqual(response.status, 201)
                    with urllib.request.urlopen(f"{base}/rum.js") as response:
                        self.assertEqual(response.headers["Content-Type"], "text/javascript")
                finally:
                    server.shutdown(); server.server_close()

if __name__ == "__main__": unittest.main()
