"""ASGI request boundary controls shared by every HTTP route."""
from __future__ import annotations
import json
from uuid import UUID, uuid4

class RequestGovernanceMiddleware:
    """Bound request bodies, attach safe request IDs and journal request outcomes."""
    def __init__(self, app, *, max_body_bytes: int = 16 * 1024 * 1024, audit_journal=None):
        if not isinstance(max_body_bytes, int) or max_body_bytes < 1:
            raise ValueError("max_body_bytes must be a positive integer")
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.audit_journal = audit_journal

    @staticmethod
    def _request_id(scope) -> str:
        supplied = next((value.decode("latin-1") for key, value in scope.get("headers", [])
                         if key.lower() == b"x-request-id"), "")
        try:
            return str(UUID(supplied))
        except (ValueError, TypeError, AttributeError):
            return str(uuid4())

    @staticmethod
    def _resource(path: str) -> str:
        parts = [part for part in path.split("/") if part]
        return "/" + "/".join(parts[:2]) if parts else "/"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = self._request_id(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        response_status = 500
        response_started = False

        async def send_with_id(message):
            nonlocal response_status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                response_status = int(message["status"])
                headers = [(k, v) for k, v in message.get("headers", [])
                           if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        content_length = next((v.decode("ascii", "ignore") for k, v in scope.get("headers", [])
                               if k.lower() == b"content-length"), None)
        if content_length:
            try:
                declared = int(content_length)
            except ValueError:
                declared = self.max_body_bytes + 1
            if declared < 0 or declared > self.max_body_bytes:
                await self._reject(send_with_id, request_id)
                self._audit(scope, request_id, 413)
                return

        chunks = []
        size = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_body_bytes:
                await self._reject(send_with_id, request_id)
                self._audit(scope, request_id, 413)
                return
            chunks.append(chunk)
            more_body = bool(message.get("more_body", False))

        body = b"".join(chunks)
        delivered = False
        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.request", "body": b"", "more_body": False}

        try:
            await self.app(scope, replay_receive, send_with_id)
        finally:
            if response_started:
                self._audit(scope, request_id, response_status)

    async def _reject(self, send, request_id: str) -> None:
        body = json.dumps({
            "error": {"code": "request_too_large",
                      "message": "Request body exceeds the configured limit"},
            "request_id": request_id,
        }, separators=(",", ":")).encode("utf-8")
        await send({"type": "http.response.start", "status": 413, "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    def _audit(self, scope, request_id: str, status: int) -> None:
        if self.audit_journal is None:
            return
        try:
            state = scope.get("state", {})
            self.audit_journal.append(
                event_type="http.request", actor_id=state.get("actor_id"),
                resource=self._resource(scope.get("path", "/")),
                outcome="success" if status < 400 else "failure",
                request_id=request_id,
                details={"method": scope.get("method", "UNKNOWN"), "status": status},
            )
        except Exception:
            return
