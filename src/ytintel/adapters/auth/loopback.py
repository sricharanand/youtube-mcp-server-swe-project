"""The temporary 127.0.0.1 listener that receives Google's redirect (IF-COM-3, IF-UI-7).

We run our own instead of InstalledAppFlow.run_local_server, which prints to stdout, waits
forever by default and logs the redirect URL with the authorization code
([[oauth-on-stdio-spike]]). This one writes nothing anywhere, answers exactly one request,
and gives up after the timeout.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

TIMEOUT_SECONDS = 300  # IF-COM-3

DONE_PAGE = (
    "<!doctype html><meta charset='utf-8'><title>ytintel</title>"
    "<p>Sign-in step finished. You can close this tab and go back to your AI client.</p>"
)


class _SilentHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass  # the default writes the request line, with the code, to stderr (SEC-6)


class LoopbackReceiver:
    def __init__(self, timeout: float = TIMEOUT_SECONDS) -> None:
        self._params: dict[str, str] | None = None
        self._server: WSGIServer = make_server(
            "127.0.0.1", 0, self._app, handler_class=_SilentHandler
        )
        self._server.timeout = timeout

    @property
    def redirect_uri(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/"

    def _app(self, environ: dict[str, Any], start_response: Any) -> list[bytes]:
        query = parse_qs(environ.get("QUERY_STRING", ""))
        self._params = {name: values[0] for name, values in query.items()}
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
        return [DONE_PAGE.encode("utf-8")]

    def wait(self) -> dict[str, str] | None:
        """Query parameters of the first request, or None on timeout. Closes the port."""
        try:
            self._server.handle_request()
        finally:
            self.close()
        return self._params

    def close(self) -> None:
        self._server.server_close()
