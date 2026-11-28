"""Run a command and relay its stdin and stdout, keeping a copy of every stdout byte.

Usage: python stdout_recorder.py RECORD_FILE COMMAND [ARGS...]

Used by test_stdio.py to see exactly what the server writes to stdout while a real MCP
client talks to it. stderr is passed straight through and not recorded.
"""

import contextlib
import subprocess
import sys
import threading


def _pump_stdin(child: subprocess.Popen[bytes]) -> None:
    assert child.stdin is not None
    try:
        for chunk in iter(lambda: sys.stdin.buffer.read1(65536), b""):
            child.stdin.write(chunk)
            child.stdin.flush()
    except (BrokenPipeError, OSError):
        pass
    finally:
        with contextlib.suppress(OSError):
            child.stdin.close()


def main() -> int:
    record_path, *command = sys.argv[1:]
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # noqa: S603
    assert child.stdout is not None
    threading.Thread(target=_pump_stdin, args=(child,), daemon=True).start()
    with open(record_path, "wb") as record:
        for chunk in iter(lambda: child.stdout.read1(65536), b""):
            record.write(chunk)
            record.flush()
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
    return child.wait()


if __name__ == "__main__":
    sys.exit(main())
