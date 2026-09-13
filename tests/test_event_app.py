import os
import tempfile
import unittest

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

if __name__ == "__main__": unittest.main()
