"""Developer-only native entry never treats normal frames as opt-in."""
import io
import json
import unittest
from unittest.mock import patch
from workflow_studio.desktop_sidecar import SidecarError, serve_sidecar


class NativeDeveloperOwnerTests(unittest.TestCase):
    BASE = {"kind": "native-hello", "protocol": 4, "nonce": "a" * 32,
            "publisherKey": None, "closeControl": 1}

    def call(self, frame, **kwargs):
        reader = io.BytesIO(json.dumps(frame).encode() + b"\n")
        with self.assertRaises(SidecarError):
            serve_sidecar(None, reader, io.BytesIO(), **kwargs)

    def test_explicit_native_p4_and_regular_opt_in_required(self):
        self.call(self.BASE, native=True, developer_owner=1)
        self.call(self.BASE, native=False, developer_owner=True)
        with patch("workflow_studio.desktop_sidecar._developer_owner_marker", return_value=True):
            self.call(dict(self.BASE, protocol=3), native=True, developer_owner=True)
            self.call(dict(self.BASE, publisherKey="a" * 64), native=True, developer_owner=True)
        with patch("workflow_studio.desktop_sidecar._developer_owner_marker", return_value=False):
            self.call(self.BASE, native=True, developer_owner=True)


if __name__ == "__main__":
    unittest.main()
