"""Paste text at cursor — uses macOS Accessibility API (AXSelectedText).

This is the same approach macOS built-in Dictation uses:
- No clipboard manipulation needed
- No keystroke simulation needed
- Works with any app that exposes AXSelectedText (including Electron/VS Code)
- Only requires Accessibility permission (which sqwr-dictate already has)

Fallback chain:
1. AXSelectedText — direct insertion at cursor (no clipboard, no keystroke)
2. Clipboard + CGEvent Cmd+V on main thread
3. Text left on clipboard — user can manually Cmd+V
"""

import subprocess
import threading
import time


# macOS virtual key code for 'V'
_V_KEY_CODE = 0x09


from Foundation import NSObject


class _PasterCmdVInvoker(NSObject):
    """Runs CGEvent Cmd+V on the main thread. Unique name avoids ObjC class conflicts."""

    def init(self):
        self = super().init()
        self._func = None
        self._result = None
        self._error = None
        self._done = None
        return self

    def invoke_(self, _):
        try:
            self._result = self._func()
        except Exception as e:
            self._error = e
        finally:
            self._done.set()


def _on_main_thread_sync(func, timeout=2.0):
    """Dispatch func to the main thread and WAIT for completion."""
    done = threading.Event()
    invoker = _PasterCmdVInvoker.alloc().init()
    invoker._func = func
    invoker._done = done
    invoker.performSelectorOnMainThread_withObject_waitUntilDone_(
        b"invoke:", None, False
    )
    done.wait(timeout)
    if invoker._error:
        raise invoker._error
    return invoker._result


class Paster:
    def __init__(self):
        self._original_clipboard: str | None = None

    def paste_text(self, text: str, target_app=None) -> None:
        """Insert text at cursor using ALL available methods simultaneously."""

        # Re-activate the app that had focus when recording started.
        if target_app is not None:
            try:
                target_app.activateWithOptions_(2)
                time.sleep(0.15)
                from AppKit import NSWorkspace
                front = NSWorkspace.sharedWorkspace().frontmostApplication()
                print(f"[sqwr] paste: target={target_app.localizedName()}, frontmost={front.localizedName()}")
            except Exception as e:
                print(f"[sqwr] could not reactivate target app: {e}")

        time.sleep(0.05)

        # Put text on clipboard FIRST (needed for Cmd+V, also serves as manual backup)
        self._set_clipboard(text)

        # Try AXSelectedText (works for native macOS text fields)
        try:
            self._insert_via_ax(text)
            print("[sqwr] paste: AXSelectedText OK")
        except Exception as e:
            print(f"[sqwr] paste: AXSelectedText skipped: {e}")

        # ALWAYS also try CGEvent Cmd+V on main thread.
        # AXSelectedText lies in Electron/VS Code (reports success but does nothing).
        # CGEvent is the reliable method for Electron apps.
        try:
            print("[sqwr] paste: CGEvent Cmd+V on main thread...")
            _on_main_thread_sync(self._do_cmd_v)
            print("[sqwr] paste: CGEvent Cmd+V sent")
        except Exception as e:
            print(f"[sqwr] paste: CGEvent failed: {e}")

        # Wait for target app to process, then leave text on clipboard
        # (don't restore — user might need to manually Cmd+V as last resort)
        time.sleep(0.3)

    def _insert_via_ax(self, text: str) -> None:
        """Insert text at cursor via Accessibility API (AXSelectedText).

        This replaces the current selection with `text`. If nothing is selected,
        it inserts at the cursor position. This is the same mechanism macOS
        built-in Dictation uses.
        """
        from ApplicationServices import (
            AXUIElementCreateSystemWide,
            AXUIElementCopyAttributeValue,
            AXUIElementSetAttributeValue,
        )

        system_wide = AXUIElementCreateSystemWide()

        # Get the focused UI element (the text field with the cursor)
        err, focused = AXUIElementCopyAttributeValue(
            system_wide, "AXFocusedUIElement", None
        )
        if err != 0:
            raise RuntimeError(f"no focused element (AX error {err})")
        if focused is None:
            raise RuntimeError("focused element is None")

        # Insert text by setting AXSelectedText
        err = AXUIElementSetAttributeValue(focused, "AXSelectedText", text)
        if err != 0:
            raise RuntimeError(f"AXSelectedText rejected (AX error {err})")

    def _save_clipboard(self) -> None:
        """Save current clipboard for later restoration."""
        try:
            result = subprocess.run(["pbpaste"], capture_output=True, timeout=1)
            self._original_clipboard = result.stdout.decode("utf-8", errors="replace")
        except Exception:
            self._original_clipboard = None

    def _set_clipboard(self, text: str) -> None:
        """Set clipboard via pbcopy (most compatible)."""
        proc = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
        proc.communicate(text.encode("utf-8"))

    def _do_cmd_v(self) -> None:
        """Send Cmd+V via CGEvent — called on main thread."""
        from Quartz import (
            CGEventSourceCreate,
            CGEventCreateKeyboardEvent,
            CGEventSetFlags,
            CGEventPost,
            kCGSessionEventTap,
            kCGEventFlagMaskCommand,
            kCGEventSourceStateHIDSystemState,
        )

        source = CGEventSourceCreate(kCGEventSourceStateHIDSystemState)

        event_down = CGEventCreateKeyboardEvent(source, _V_KEY_CODE, True)
        if event_down is None:
            raise RuntimeError("CGEventCreateKeyboardEvent returned None")
        CGEventSetFlags(event_down, kCGEventFlagMaskCommand)
        CGEventPost(kCGSessionEventTap, event_down)

        time.sleep(0.02)

        event_up = CGEventCreateKeyboardEvent(source, _V_KEY_CODE, False)
        if event_up is None:
            raise RuntimeError("CGEventCreateKeyboardEvent (key-up) returned None")
        CGEventSetFlags(event_up, kCGEventFlagMaskCommand)
        CGEventPost(kCGSessionEventTap, event_up)

    def _restore_clipboard(self) -> None:
        """Restore original clipboard content."""
        if self._original_clipboard is not None:
            proc = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            proc.communicate(self._original_clipboard.encode("utf-8"))
