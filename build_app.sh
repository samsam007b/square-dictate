#!/bin/bash
# Build sqwr-dictate.app bundle and install to /Applications
# Preserves Accessibility permissions across rebuilds via in-place update + ad-hoc codesign.
set -e

APP_NAME="sqwr-dictate"
BUNDLE_ID="be.sqwr.dictate"
APP_DIR="/Applications/${APP_NAME}.app"
CONTENTS="${APP_DIR}/Contents"
MACOS="${CONTENTS}/MacOS"
RESOURCES="${CONTENTS}/Resources"

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="${PROJECT_DIR}/src"
VENV_SITE="${PROJECT_DIR}/.venv/lib/python3.13/site-packages"
ICONS_DIR="${PROJECT_DIR}/icons"
PYTHON="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13"

echo "==> Building ${APP_NAME}.app..."

# Create bundle structure (no rm -rf — preserves TCC/Accessibility permissions)
mkdir -p "${MACOS}" "${RESOURCES}"

# ── Launcher binary (arm64, EMBEDS Python) ──
# Uses Py_BytesMain() instead of execv() so the process STAYS as "sqwr-dictate".
# This is critical: macOS TCC checks the running binary's identity for permissions.
# With execv(), the process becomes "Python" and loses sqwr-dictate's Accessibility.
# With Py_BytesMain(), the process IS sqwr-dictate → permissions apply correctly.
#
# IMPORTANT: We skip recompilation if the binary already exists with the same paths.
# Recompiling = new binary hash = macOS TCC resets ALL permissions (Accessibility, Mic).
# This is why users were asked for permissions on every rebuild.
LAUNCHER_C="${PROJECT_DIR}/launcher.c"
LAUNCHER_BIN="${MACOS}/${APP_NAME}"
PY_FRAMEWORK="/Library/Frameworks/Python.framework/Versions/3.13"

NEEDS_COMPILE=false
if [ ! -f "${LAUNCHER_BIN}" ]; then
    NEEDS_COMPILE=true
    echo "    Launcher binary not found — compiling..."
elif ! strings "${LAUNCHER_BIN}" | grep -q "${SRC_DIR}"; then
    NEEDS_COMPILE=true
    echo "    Launcher paths changed — recompiling..."
fi

if [ "$NEEDS_COMPILE" = true ]; then
    # Write launcher.c with embedded Python
    cat > "${LAUNCHER_C}" << CSRC
#include <Python.h>
#include <stdlib.h>

#define SRC     "${SRC_DIR}"
#define VENV    "${VENV_SITE}"

int main(int argc, char *argv[]) {
    setenv("PYTHONPATH", SRC ":" VENV, 1);
    char *py_args[] = { "sqwr-dictate", "-u", "-m", "sqwr_dictate", NULL };
    return Py_BytesMain(4, py_args);
}
CSRC

    clang -arch arm64 \
        -I"${PY_FRAMEWORK}/include/python3.13" \
        -L"${PY_FRAMEWORK}/lib" \
        -lpython3.13 \
        -Wl,-rpath,"${PY_FRAMEWORK}/lib" \
        -o "${LAUNCHER_BIN}" "${LAUNCHER_C}"
    chmod +x "${LAUNCHER_BIN}"
    echo "    Launcher compiled as arm64 Mach-O (embedded Python)"
else
    echo "    Launcher binary unchanged — skipping compile (preserves permissions)"
fi

# ── Info.plist ──
cat > "${CONTENTS}/Info.plist" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleDisplayName</key>
    <string>sqwr-dictate</string>
    <key>CFBundleIdentifier</key>
    <string>${BUNDLE_ID}</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundleExecutable</key>
    <string>${APP_NAME}</string>
    <key>CFBundleIconFile</key>
    <string>sqwr</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>sqwr-dictate a besoin du micro pour enregistrer votre voix et la transcrire en texte.</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>LSArchitecturePriority</key>
    <array>
        <string>arm64</string>
    </array>
    <key>LSRequiresNativeExecution</key>
    <true/>
</dict>
</plist>
PLIST

# ── Icon ──
if [ -f "${ICONS_DIR}/sqwr.icns" ]; then
    cp "${ICONS_DIR}/sqwr.icns" "${RESOURCES}/sqwr.icns"
    echo "    Icon copied"
fi

# ── Ad-hoc code signature ──
# Only re-sign if the binary was recompiled. Re-signing with --force generates a
# new code signature hash, which can cause macOS TCC to invalidate permissions.
if [ "$NEEDS_COMPILE" = true ]; then
    codesign --force --deep --sign - "${APP_DIR}" 2>/dev/null && echo "    Signed (ad-hoc)" || echo "    Warning: codesign failed"
else
    echo "    Signature unchanged (preserves permissions)"
fi

# ── Clear quarantine ──
xattr -cr "${APP_DIR}" 2>/dev/null && echo "    Quarantine cleared"

echo "==> ${APP_NAME}.app installed in /Applications"
echo ""
echo "==> First install only — add to:"
echo "    System Settings > Privacy & Security > Accessibility  (enable sqwr-dictate)"
echo "    System Settings > Privacy & Security > Microphone     (enable sqwr-dictate)"
echo ""
echo "==> Launch with: open /Applications/${APP_NAME}.app"
