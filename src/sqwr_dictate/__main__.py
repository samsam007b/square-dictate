"""Entry point: python -m sqwr_dictate."""

import os
import signal
import sys
import traceback

from .constants import CONFIG_DIR

_PID_FILE = os.path.join(CONFIG_DIR, "sqwr-dictate.pid")
_LOG_FILE = os.path.join(CONFIG_DIR, "crash.log")
_RUN_LOG = os.path.join(CONFIG_DIR, "run.log")


def _setup_logging():
    """Redirect ALL output to run.log — write directly to file object."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    # Open log file directly as Python file (not via fd redirect)
    _log = open(_RUN_LOG, "w", buffering=1)
    sys.stdout = _log
    sys.stderr = _log
    # Also redirect C-level output
    try:
        fd = _log.fileno()
        os.dup2(fd, 1)
        os.dup2(fd, 2)
    except Exception:
        pass
    print("[sqwr] === LOG START ===", flush=True)


def _log_crash(exc):
    """Write crash info to a log file (visible even without terminal)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(_LOG_FILE, "w") as f:
        f.write(f"sqwr-dictate crash log\n{'='*40}\n")
        traceback.print_exc(file=f)


def _is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def _activate_existing(pid: int):
    try:
        os.kill(pid, signal.SIGUSR1)
    except OSError:
        pass


def _ensure_single_instance():
    os.makedirs(CONFIG_DIR, exist_ok=True)

    if os.path.exists(_PID_FILE):
        try:
            with open(_PID_FILE) as f:
                old_pid = int(f.read().strip())
            if _is_pid_alive(old_pid) and old_pid != os.getpid():
                _activate_existing(old_pid)
                sys.exit(0)
        except (ValueError, FileNotFoundError):
            pass

    with open(_PID_FILE, "w") as f:
        f.write(str(os.getpid()))


def _cleanup(*_):
    try:
        os.unlink(_PID_FILE)
    except FileNotFoundError:
        pass


def _fix_path():
    """Ensure Homebrew bin dirs are in PATH — .app bundles launched from
    Finder/Dock inherit a minimal PATH that excludes /opt/homebrew/bin,
    which is needed for ffmpeg (used by mlx_whisper to decode audio files)."""
    extra = ["/opt/homebrew/bin", "/usr/local/bin"]
    path = os.environ.get("PATH", "")
    missing = [p for p in extra if p not in path.split(":")]
    if missing:
        os.environ["PATH"] = ":".join(missing) + ":" + path


def main():
    try:
        _fix_path()
        _setup_logging()
        _ensure_single_instance()
        import atexit
        atexit.register(_cleanup)
        signal.signal(signal.SIGTERM, lambda *_: (_cleanup(), sys.exit(0)))

        from .app import SqwrDictateApp
        app = SqwrDictateApp()
        app.run()
    except Exception as e:
        _log_crash(e)
        raise


if __name__ == "__main__":
    main()
