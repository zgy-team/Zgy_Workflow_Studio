"""Private, bounded protocol2 signature exchange with the trusted native owner.

The parent owns both local pipes and its compiled-in trust configuration.
This module does not use a network, read credentials, load a crypto package,
or accept a path, URL or command from the peer.
"""
import base64
import hashlib
import re
import secrets

from .desktop_sidecar import SidecarError, _read_frame, _write_frame


_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_MAX_MANIFEST = 128 * 1024
_MAX_REQUESTS = 8


class NativeResourceProtocol:
    def __init__(self, hello, reader, writer):
        if (set(hello) != {"kind", "protocol", "nonce", "publisherKey"}
                or hello["kind"] != "native-hello"
                or type(hello["protocol"]) is not int or hello["protocol"] != 2
                or not isinstance(hello["nonce"], str) or not _HEX32.fullmatch(hello["nonce"])):
            raise SidecarError("Invalid native resource startup handshake")
        key = hello["publisherKey"]
        if key is not None and (type(key) is not str or not _HEX64.fullmatch(key)):
            raise SidecarError("Malformed native publisher identity")
        self.nonce = hello["nonce"]
        self.key = None if key is None else bytes.fromhex(key)
        self.reader = reader
        self.writer = writer
        self.count = 0
        self.failed = False

    def exchange(self, manifest, signature):
        if (self.failed or self.key is None or self.count >= _MAX_REQUESTS
                or type(manifest) is not bytes or not 0 < len(manifest) <= _MAX_MANIFEST
                or type(signature) is not bytes or len(signature) != 64):
            raise SidecarError("Native signature exchange unavailable")
        self.count += 1
        request_id = secrets.token_hex(16)
        digest = hashlib.sha256(manifest).hexdigest()
        try:
            _write_frame(self.writer, {
                "kind": "native-verify", "protocol": 2, "nonce": self.nonce,
                "requestId": request_id, "manifestSha256": digest,
                "manifestBase64": base64.b64encode(manifest).decode("ascii"),
                "signatureBase64": base64.b64encode(signature).decode("ascii"),
            })
            reply = _read_frame(self.reader)
            if (set(reply) != {"kind","protocol","nonce","requestId","manifestSha256","verified"}
                    or reply["kind"] != "native-verified"
                    or type(reply["protocol"]) is not int or reply["protocol"] != 2
                    or reply["nonce"] != self.nonce or reply["requestId"] != request_id
                    or reply["manifestSha256"] != digest
                    or type(reply["verified"]) is not bool):
                raise SidecarError("Native signature verification reply mismatch")
        except Exception:
            self.failed = True
            raise
        if not reply["verified"]:
            self.failed = True
        return {"manifestSha256":digest, "verified":reply["verified"]}

    def ready(self, port, version, status, resource):
        return {"kind":"native-ready","protocol":2,"nonce":self.nonce,"version":version,
                "mode":"authoring","port":port,"resourceStatus":status,"resource":resource}
