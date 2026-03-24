"""py2app setup — builds sqwr-dictate.app for macOS."""

from setuptools import setup

APP = ["src/sqwr_dictate/__main__.py"]

DATA_FILES = [
    ("icons", [
        "icons/idle.png",
        "icons/recording.png",
        "icons/transcribing.png",
        "icons/error.png",
    ]),
]

OPTIONS = {
    "argv_emulation": False,
    "plist": {
        "CFBundleName": "sqwr-dictate",
        "CFBundleDisplayName": "sqwr-dictate",
        "CFBundleIdentifier": "be.sqwr.dictate",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "LSUIElement": True,  # Hide from Dock (menubar-only)
        "NSMicrophoneUsageDescription": (
            "sqwr-dictate a besoin du micro pour enregistrer votre voix "
            "et la transcrire en texte."
        ),
    },
    "packages": [
        "rumps",
        "sounddevice",
        "mlx_whisper",
        "mlx",
        "torch",
        "numpy",
        "sqwr_dictate",
    ],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
