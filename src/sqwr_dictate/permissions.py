"""macOS permission checks for Accessibility and Microphone."""

import subprocess


def check_accessibility() -> bool:
    """Check if the app has Accessibility permission (needed for hotkey + paste)."""
    try:
        from ApplicationServices import AXIsProcessTrusted
        return AXIsProcessTrusted()
    except ImportError:
        return False


def check_accessibility_deep() -> bool:
    """Verify Accessibility actually works (not just TCC entry).

    AXIsProcessTrusted() can return True even when the TCC entry is stale
    (binary hash changed). This test actually tries the AX API to confirm.
    """
    try:
        from ApplicationServices import (
            AXUIElementCreateSystemWide,
            AXUIElementCopyAttributeValue,
        )
        system = AXUIElementCreateSystemWide()
        err, _ = AXUIElementCopyAttributeValue(system, "AXFocusedUIElement", None)
        # -25211 = kAXErrorAPIDisabled → stale TCC entry
        if err == -25211:
            return False
        # Any other result (including "no focused element") means API is working
        return True
    except Exception:
        return False


def reset_and_request_accessibility() -> None:
    """Nuclear reset: clear stale TCC entry, then trigger fresh system dialog."""
    # Step 1: Clear the stale TCC entry for our bundle ID
    try:
        subprocess.run(
            ["tccutil", "reset", "Accessibility", "be.sqwr.dictate"],
            capture_output=True, timeout=5,
        )
        print("[sqwr] TCC entry reset for be.sqwr.dictate")
    except Exception as e:
        print(f"[sqwr] tccutil reset failed: {e}")

    # Step 2: Trigger the macOS Accessibility prompt dialog
    try:
        from ApplicationServices import AXIsProcessTrustedWithOptions
        from Foundation import NSDictionary
        options = NSDictionary.dictionaryWithObject_forKey_(
            True, "AXTrustedCheckOptionPrompt"
        )
        AXIsProcessTrustedWithOptions(options)
        print("[sqwr] Accessibility dialog triggered")
    except Exception as e:
        print(f"[sqwr] AXIsProcessTrustedWithOptions failed: {e}")
        # Fallback: open System Settings
        subprocess.run([
            "open",
            "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
        ])


def request_accessibility() -> None:
    """Open System Settings > Accessibility pane (cannot grant programmatically)."""
    subprocess.run([
        "open",
        "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    ])


def check_microphone() -> bool:
    """Check if microphone permission is granted."""
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
        status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio)
        return status == 3  # AVAuthorizationStatusAuthorized
    except ImportError:
        return False


def request_microphone() -> None:
    """Request microphone permission (triggers macOS dialog)."""
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
        AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AVMediaTypeAudio, lambda granted: None
        )
    except ImportError:
        pass
