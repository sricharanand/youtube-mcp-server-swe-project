"""The temporary 127.0.0.1 listener that receives Google's redirect (IF-COM-3, IF-UI-7).

We run our own instead of InstalledAppFlow.run_local_server, which prints to stdout, waits
forever by default and logs the redirect URL with the authorization code
([[oauth-on-stdio-spike]]). This one writes nothing anywhere, answers only Google's
redirect, and gives up after the timeout.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

TIMEOUT_SECONDS = 300  # IF-COM-3
CONNECTION_TIMEOUT_SECONDS = 30  # a client that connects and then sends nothing (IF-COM-3)
CALLBACK_PATH = "/"

DONE_PAGE = (
    "<!doctype html><meta charset='utf-8'><title>ytintel</title>"
    "<p>Sign-in step finished. You can close this tab and go back to your AI client.</p>"
)

NOT_FOUND_PAGE = "<!doctype html><meta charset='utf-8'><title>ytintel</title><p>Not found.</p>"


class _SilentHandler(WSGIRequestHandler):
    # StreamRequestHandler.setup() puts this on the connection, so a client that opens a
    # socket and sends nothing cannot block the read past the overall deadline (IF-COM-3).
    timeout = CONNECTION_TIMEOUT_SECONDS

    def log_message(self, format: str, *args: Any) -> None:
        pass  # the default writes the request line, with the code, to stderr (SEC-6)


class LoopbackReceiver:
    def __init__(self, timeout: float = TIMEOUT_SECONDS) -> None:
        self._params: dict[str, str] | None = None
        self._server: WSGIServer = make_server(
            "127.0.0.1", 0, self._app, handler_class=_SilentHandler
        )
        self._timeout = timeout

    @property
    def redirect_uri(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/"

    @staticmethod
    def _is_the_redirect(params: dict[str, str]) -> bool:
        # Google's redirect always carries state, plus either code or error.
        return bool(params.get("state")) and bool(params.get("code") or params.get("error"))

    def _app(self, environ: dict[str, Any], start_response: Any) -> list[bytes]:
        query = parse_qs(environ.get("QUERY_STRING", ""))
        params = {name: values[0] for name, values in query.items()}
        if environ.get("PATH_INFO", CALLBACK_PATH) != CALLBACK_PATH or not self._is_the_redirect(
            params
        ):
            # A browser preconnect, a probe or a port scan must not use up the listener
            # and leave the real redirect to find a closed port.
            start_response("404 Not Found", [("Content-Type", "text/html; charset=utf-8")])
            return [NOT_FOUND_PAGE.encode("utf-8")]
        self._params = params
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
        return [DONE_PAGE.encode("utf-8")]

    def wait(self) -> dict[str, str] | None:
        """Query parameters of Google's redirect, or None once the timeout passes.

        Keeps answering requests until one of them is the redirect, so an early
        unrelated request does not end the wait. Closes the port either way.
        """
        deadline = time.monotonic() + self._timeout
        try:
            while self._params is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._server.timeout = remaining
                self._server.handle_request()
        finally:
            self.close()
        return self._params

    def close(self) -> None:
        self._server.server_close()
