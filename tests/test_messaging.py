import unittest
from types import SimpleNamespace
from csokimento.messaging import Client


class MessageValidationTests(unittest.TestCase):
    def test_non_object_and_invalid_json_are_ignored(self):
        accepted = []
        client = Client.__new__(Client)
        client.handler = lambda topic, payload: accepted.append(payload)
        for raw in (b"null", b"[]", b"3", b"{", b"\xff"):
            client._message(None, None, SimpleNamespace(topic="test", payload=raw))
        client._message(None, None, SimpleNamespace(topic="test", payload=b'{"sample_id":1}'))
        self.assertEqual(accepted, [{"sample_id": 1}])
