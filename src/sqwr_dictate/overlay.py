"""Floating transcription overlay — shows recording status and transcribed text."""

from AppKit import (
    NSPanel,
    NSTextField,
    NSColor,
    NSFont,
    NSScreen,
    NSWindowStyleMaskBorderless,
    NSWindowStyleMaskNonactivatingPanel,
    NSBackingStoreBuffered,
    NSFloatingWindowLevel,
    NSView,
)
from Foundation import NSMakeRect, NSObject
import objc
import threading


# Non-activating panel level (stays above other windows but doesn't steal focus)
_PANEL_LEVEL = NSFloatingWindowLevel + 1


class _NonActivatingPanel(NSPanel):
    """NSPanel subclass that never becomes key or main window."""

    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class _MainThreadInvoker(NSObject):
    """Helper to dispatch Python callables to the main thread."""

    def initWithBlock_(self, block):
        self = objc.super(_MainThreadInvoker, self).init()
        if self is None:
            return None
        self._block = block
        return self

    def invoke_(self, _):
        if self._block:
            self._block()


def _on_main_thread(func):
    """Dispatch a function to the main thread (required for UI updates)."""
    invoker = _MainThreadInvoker.alloc().initWithBlock_(func)
    invoker.performSelectorOnMainThread_withObject_waitUntilDone_(
        b"invoke:", None, False
    )


class TranscriptionOverlay:
    """Floating panel showing recording/transcription status."""

    def __init__(self):
        self._panel = None
        self._label = None
        self._hide_timer = None
        self._setup()

    def _setup(self):
        screen = NSScreen.mainScreen().frame()
        width = 500
        height = 50
        x = (screen.size.width - width) / 2
        y = screen.size.height - 120  # near top of screen

        style = NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
        self._panel = _NonActivatingPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, width, height),
            style,
            NSBackingStoreBuffered,
            False,
        )
        self._panel.setLevel_(_PANEL_LEVEL)
        self._panel.setOpaque_(False)
        self._panel.setAlphaValue_(0.92)
        self._panel.setBackgroundColor_(
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.12, 0.12, 0.14, 0.92)
        )
        self._panel.setHasShadow_(True)
        self._panel.setMovableByWindowBackground_(True)
        self._panel.setHidesOnDeactivate_(False)

        # Round corners
        content = self._panel.contentView()
        content.setWantsLayer_(True)
        content.layer().setCornerRadius_(14)
        content.layer().setMasksToBounds_(True)

        # Text label
        self._label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(20, 8, width - 40, height - 16)
        )
        self._label.setStringValue_("")
        self._label.setBezeled_(False)
        self._label.setDrawsBackground_(False)
        self._label.setEditable_(False)
        self._label.setSelectable_(False)
        self._label.setTextColor_(NSColor.whiteColor())
        self._label.setFont_(NSFont.systemFontOfSize_weight_(15, 0.3))
        self._label.setAlignment_(1)  # NSCenterTextAlignment
        self._label.setLineBreakMode_(5)  # NSLineBreakByTruncatingTail
        content.addSubview_(self._label)

    def show_recording(self):
        """Show 'Recording...' overlay."""
        def _do():
            self._cancel_hide_timer()
            self._label.setStringValue_("Enregistrement...")
            self._label.setTextColor_(
                NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.35, 0.3, 1.0)
            )
            self._panel.orderFront_(None)
        _on_main_thread(_do)

    def show_transcribing(self):
        """Show 'Transcribing...' overlay."""
        def _do():
            self._cancel_hide_timer()
            self._label.setStringValue_("Transcription...")
            self._label.setTextColor_(
                NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.8, 0.2, 1.0)
            )
            self._panel.orderFront_(None)
        _on_main_thread(_do)

    def show_result(self, text: str):
        """Show transcribed text, then auto-hide after 2.5 seconds."""
        def _do():
            self._cancel_hide_timer()
            self._label.setStringValue_(text)
            self._label.setTextColor_(
                NSColor.colorWithCalibratedRed_green_blue_alpha_(0.4, 1.0, 0.5, 1.0)
            )
            self._panel.orderFront_(None)
            # Auto-hide after 2.5 seconds
            self._hide_timer = threading.Timer(2.5, self.hide)
            self._hide_timer.start()
        _on_main_thread(_do)

    def show_error(self, msg: str = "Erreur"):
        """Show error message."""
        def _do():
            self._cancel_hide_timer()
            self._label.setStringValue_(msg)
            self._label.setTextColor_(
                NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.3, 0.3, 1.0)
            )
            self._panel.orderFront_(None)
            self._hide_timer = threading.Timer(2.0, self.hide)
            self._hide_timer.start()
        _on_main_thread(_do)

    def hide(self):
        """Hide the overlay."""
        def _do():
            self._panel.orderOut_(None)
        _on_main_thread(_do)

    def _cancel_hide_timer(self):
        if self._hide_timer:
            self._hide_timer.cancel()
            self._hide_timer = None
