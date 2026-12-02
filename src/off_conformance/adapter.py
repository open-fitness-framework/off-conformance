"""Starting adapter processes (docs/adapter-protocol.md, "Process").

The adapter command is split by POSIX shell rules and started without a shell (AC-7). Every
process runs in a new session (Linux, macOS) or a new process group (Windows), so a timeout or an
interruption kills the whole process tree, children included (AC-9, EC-4): with ``killpg`` on
POSIX systems and with ``taskkill /T`` on Windows. stdout and stderr go to files, not pipes, so a
child that keeps them open cannot block the runner; only the first ``MAX_OUTPUT_BYTES`` of each
are kept.
"""

import contextlib
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_BYTES = 64 * 1024
"""stdout and stderr of an adapter call are kept up to this size (AC-39)."""


class AdapterStartError(Exception):
    """The adapter command cannot be started (EC-1)."""


class InterruptedRunError(Exception):
    """The run was interrupted; no further adapter process is started (EC-4)."""


def split_command(command: str) -> list[str]:
    """Split ``command`` into arguments by POSIX shell rules, without interpreting anything else.

    Raises ``ValueError`` for an empty command or unbalanced quotes.
    """
    argv = shlex.split(command, posix=True)
    if not argv:
        raise ValueError("the adapter command is empty")
    return argv


@dataclass(frozen=True)
class Output:
    """Captured output of a stream: the first ``MAX_OUTPUT_BYTES`` and the total size."""

    data: bytes
    size: int


@dataclass(frozen=True)
class Call:
    """The outcome of one adapter process."""

    exit_code: int | None
    """The exit code; negative for a signal; ``None`` after a timeout."""
    stdout: Output
    stderr: Output
    duration: float


class ProcessTracker:
    """The adapter processes running in one run, so an interruption can kill them all."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: dict[int, subprocess.Popen[bytes]] = {}
        self._interrupted = False

    @property
    def interrupted(self) -> bool:
        """Whether ``kill_all`` was called."""
        return self._interrupted

    def start(
        self, argv: Sequence[str], cwd: Path, stdout: int, stderr: int
    ) -> subprocess.Popen[bytes]:
        """Start ``argv`` in a new session; raise ``InterruptedRunError`` after ``kill_all``."""
        with self._lock:
            if self._interrupted:
                raise InterruptedRunError
            try:
                if sys.platform == "win32":
                    process = subprocess.Popen(  # noqa: S603 - the adapter is run without a shell
                        list(argv),
                        cwd=cwd,
                        stdin=subprocess.DEVNULL,
                        stdout=stdout,
                        stderr=stderr,
                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                    )
                else:
                    process = subprocess.Popen(  # noqa: S603 - the adapter is run without a shell
                        list(argv),
                        cwd=cwd,
                        stdin=subprocess.DEVNULL,
                        stdout=stdout,
                        stderr=stderr,
                        start_new_session=True,
                    )
            except OSError as error:
                raise AdapterStartError(
                    f"adapter cannot be started: {argv[0]}: {error.strerror or error}"
                ) from None
            self._running[process.pid] = process
            return process

    def finish(self, process: subprocess.Popen[bytes]) -> None:
        """Kill what is left of the process tree of ``process`` and forget it."""
        kill_tree(process)
        with self._lock:
            self._running.pop(process.pid, None)

    def kill_all(self) -> None:
        """Kill every running adapter process tree; no further process starts (EC-4)."""
        with self._lock:
            self._interrupted = True
            running = list(self._running.values())
        for process in running:
            kill_tree(process)


def kill_tree(process: subprocess.Popen[bytes]) -> None:
    """Kill the process tree of ``process``, if anything of it is still running.

    On Linux and macOS the adapter leads its own session, so ``SIGKILL`` to its process group
    also reaches children that outlived it. On Windows, ``taskkill /T`` kills the process and its
    children while the process runs (timeout, interruption); once it has exited, Windows no
    longer links its children to it, and its process id may already belong to another process,
    so nothing is killed then.
    """
    if sys.platform == "win32":
        if process.poll() is None:
            subprocess.run(  # noqa: S603 - fixed arguments, no shell
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],  # noqa: S607 - system tool
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)


def _read(path: Path) -> Output:
    with path.open("rb") as stream:
        data = stream.read(MAX_OUTPUT_BYTES)
        size = os.fstat(stream.fileno()).st_size
    return Output(data, size)


def run_adapter(
    argv: Sequence[str],
    cwd: Path,
    capture: Path,
    timeout: float,
    tracker: ProcessTracker,
) -> Call:
    """Run ``argv`` with working directory ``cwd`` and the inherited environment.

    stdout and stderr are written to files in the existing directory ``capture``. After
    ``timeout`` seconds the process group is killed and the call has no exit code. Raises
    ``AdapterStartError`` if the command cannot be started and ``InterruptedRunError`` after an
    interruption.
    """
    out_path = capture / "stdout"
    err_path = capture / "stderr"
    with out_path.open("wb") as out, err_path.open("wb") as err:
        started = time.monotonic()
        process = tracker.start(argv, cwd, out.fileno(), err.fileno())
        try:
            exit_code: int | None = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            process.wait()
            exit_code = None
        finally:
            tracker.finish(process)
        duration = time.monotonic() - started
    if tracker.interrupted:
        raise InterruptedRunError
    return Call(exit_code, _read(out_path), _read(err_path), duration)
