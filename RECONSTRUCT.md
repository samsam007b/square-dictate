# sqwr-dictate — Blueprint de reconstruction complète

> Document destiné à Claude Code pour recréer l'application de zéro, sur n'importe quel Mac Apple Silicon, du premier coup. Contient l'architecture, le design system, les patterns critiques, les bugs connus et comment les éviter.

---

## 1. Vue d'ensemble

**sqwr-dictate** est une app macOS menubar de dictée vocale 100% locale.

- **Hotkey** : maintenir Right Option → parle → relâcher → le texte est collé au curseur
- **Double tap** : deux tapes rapides sur Right Option → mode toggle (mains libres)
- **Left Option** : même comportement, langue secondaire
- **Auto-chunk** : toutes les 90 secondes lors d'une longue dictée, colle automatiquement sans interrompre l'enregistrement
- **Import audio** : importer un fichier wav/mp3/m4a/flac et le transcrire
- **Dashboard** : fenêtre avec historique, dictionnaire de remplacements, réglages
- **100% local** : MLX Whisper sur Apple Silicon, aucun réseau requis

### Contraintes système
- macOS uniquement (AppKit/NSEvent)
- Apple Silicon obligatoire (MLX framework)
- Python 3.11–3.13 (pas 3.14 — MLX pas encore compatible)
- Permissions requises : Microphone + Accessibilité

---

## 2. Stack technique

```
rumps>=0.4.0                          # Menubar macOS
sounddevice>=0.4.6                    # Capture audio
mlx-whisper>=0.4.0                    # Transcription locale Apple Silicon
mlx>=0.5.0                            # Backend MLX
numpy>=1.26.0                         # Traitement audio
pyobjc-framework-Cocoa>=10.0          # AppKit (UI, NSEvent)
pyobjc-framework-Quartz>=10.0         # CGEvent (simulation Cmd+V)
pyobjc-framework-AVFoundation>=10.0   # Permissions microphone
pyobjc-framework-ApplicationServices>=10.0
```

> `torch` est listé dans requirements.txt mais n'est pas utilisé activement — le VAD est energy-based numpy pur. Peut être omis si non nécessaire.

---

## 3. Structure des fichiers

```
sqwr-dictate/
├── src/sqwr_dictate/
│   ├── __init__.py
│   ├── __main__.py        # Entry point : single instance + crash log
│   ├── app.py             # SqwrDictateApp (rumps.App) — orchestrateur
│   ├── constants.py       # Constantes audio, modèles, chemins config
│   ├── config.py          # Config JSON (~/.config/sqwr-dictate/config.json)
│   ├── history.py         # DictationHistory JSON (500 entrées max)
│   ├── dictionary.py      # Dictionary : remplacements personnalisés post-transcription
│   ├── recorder.py        # AudioRecorder : sounddevice InputStream + consume() atomique
│   ├── vad.py             # SilenceTrimmer : VAD energy-based numpy
│   ├── transcriber.py     # Transcriber : mlx_whisper.transcribe()
│   ├── formatter.py       # format_segments() : paragraphes, listes, ponctuation
│   ├── pipeline.py        # DictationPipeline : orchestration record→VAD→transcribe→paste
│   ├── hotkey.py          # HotkeyManager : NSEvent global monitor, Right/Left Option
│   ├── paster.py          # Paster : clipboard save→set→CGEvent Cmd+V→restore
│   ├── overlay.py         # TranscriptionOverlay : panneau flottant statut
│   ├── main_window.py     # HistoryWindow : dashboard SQWR (Historique/Dictionnaire/Réglages)
│   └── permissions.py     # check/request Accessibilité + Microphone
├── icons/                 # idle.png, recording.png, transcribing.png, error.png, app_icon.png
├── pyproject.toml
├── requirements.txt
├── run.sh                 # Lance avec le bon PYTHONPATH (terminal)
├── build_app.sh           # Construit /Applications/sqwr-dictate.app
└── launcher.c             # Launcher arm64 compilé (généré par build_app.sh)
```

---

## 4. Architecture et flux de données

```
[Right Option down]
        │
        ▼
HotkeyManager._on_key_down()
        │
        ▼
DictationPipeline.start_recording(language)
  ├─ Guard: is_loaded? non → return (flag _is_recording=False)
  ├─ transcriber.set_language(language)
  ├─ _is_recording = True
  ├─ _recording_start = time.time()
  ├─ AudioRecorder.start()           → sounddevice.InputStream (background thread)
  └─ _schedule_chunk()               → Timer 90s → _auto_chunk()

[Right Option up]
        │
        ▼
DictationPipeline.stop_recording_and_transcribe()
  ├─ Guard: _is_recording? non → return
  ├─ _is_recording = False
  ├─ _cancel_chunk()
  ├─ audio = AudioRecorder.stop()    → consume() atomique
  └─ Thread → _process(audio, keep_recording=False)
                ├─ VAD trim (SilenceTrimmer)
                ├─ mlx_whisper.transcribe()
                ├─ Filtre hallucinations
                ├─ format_segments() ou format_plain()
                ├─ Dictionary.apply()
                ├─ on_transcription(text, duration) → history + overlay
                └─ Paster.paste_text()  → pbcopy → CGEvent Cmd+V → restore clipboard

[Auto-chunk @ 90s]
        │
        ▼
_auto_chunk()
  ├─ audio = AudioRecorder.consume()  → atomique, recording continue
  └─ Thread → _process(audio, keep_recording=True)
                └─ (même pipeline, state reste "recording", ajoute espace final)
```

---

## 5. Patterns critiques — à respecter impérativement

### 5.1 Classes PyObjC : noms globaux uniques

**RÈGLE ABSOLUE** : PyObjC enregistre chaque sous-classe de `NSObject` dans le runtime Objective-C **global** par son nom Python. Deux classes avec le même nom dans deux modules différents = crash fatal au démarrage.

```
objc.error: _MainThreadInvoker is overriding existing Objective-C class
```

✅ Solution : centraliser les helpers ObjC partagés dans un seul module (ex: `overlay.py`) et les importer depuis les autres modules.

```python
# overlay.py — définit UNE SEULE FOIS
class _MainThreadInvoker(NSObject): ...
def _on_main_thread(func): ...

# app.py — importe, ne redéfinit PAS
from .overlay import TranscriptionOverlay, _on_main_thread
```

**Toutes les classes NSObject du projet :**
| Classe | Module unique |
|--------|--------------|
| `_MainThreadInvoker` | overlay.py |
| `_WindowDelegate` | main_window.py |
| `_ActionHelper` | main_window.py |
| `_CopyHelper` | main_window.py |
| `_FlippedView` | main_window.py |

### 5.2 Thread safety UI : toujours dispatcher sur le main thread

AppKit exige que toutes les modifications UI se fassent sur le main thread. Les callbacks de transcription arrivent depuis des background threads.

```python
# Pattern _on_main_thread (dans overlay.py)
class _MainThreadInvoker(NSObject):
    def initWithBlock_(self, block):
        self = objc.super(_MainThreadInvoker, self).init()
        self._block = block
        return self
    def invoke_(self, _):
        if self._block:
            self._block()

def _on_main_thread(func):
    invoker = _MainThreadInvoker.alloc().initWithBlock_(func)
    invoker.performSelectorOnMainThread_withObject_waitUntilDone_(
        b"invoke:", None, False
    )

# Usage dans app.py pour icon + status_item
def _update_state(self, state):
    icon = self._icon_path(...)
    text = f"Status: {status_map[state]}"
    def _ui_update():
        self.icon = icon
        self._status_item.title = text
    _on_main_thread(_ui_update)
```

### 5.3 consume() atomique — zéro perte audio

```python
# recorder.py
def consume(self) -> np.ndarray | None:
    """Extrait tout l'audio accumulé et remet le buffer à zéro. L'InputStream continue."""
    with self._lock:                          # lock atomique
        if not self._chunks:
            return None
        audio = np.concatenate(self._chunks, axis=0).flatten()
        self._chunks = []                     # reset atomique pendant que stream continue
        return audio

def stop(self) -> np.ndarray | None:
    self._stop_event.set()
    if self._thread:
        self._thread.join(timeout=2.0)
        self._thread = None
    return self.consume()                     # récupère le reste
```

### 5.4 Sérialisation MLX — un seul appel à la fois

`mlx_whisper.transcribe()` n'est pas thread-safe. Un `threading.Lock` sérialise tous les appels :

```python
self._transcription_lock = threading.Lock()

def _process(self, audio, keep_recording):
    with self._transcription_lock:     # bloque si un autre chunk est en cours
        result = self._transcriber.transcribe_with_segments(audio)
        ...

def _wait_idle(self):
    with self._transcription_lock:     # attend la fin de tout chunk auto
        self._on_state_change("idle")
```

### 5.5 Guard _is_recording

Si l'utilisateur appuie sur la hotkey avant que le modèle soit chargé, `start_recording` retourne immédiatement sans démarrer le recorder. Sans guard, `stop_recording` calculerait `time.time() - 0` = durée de ~56 ans.

```python
self._is_recording: bool = False

def start_recording(self, language=None):
    if not self._transcriber.is_loaded:
        return                          # NE PAS mettre _is_recording = True ici
    self._is_recording = True
    self._recording_start = time.time()
    self._recorder.start()

def stop_recording_and_transcribe(self):
    if not self._is_recording:
        return                          # start ignoré, rien à stopper
    self._is_recording = False
    ...
```

### 5.6 Index de suppression avec filtre de recherche

Quand une recherche filtre l'historique, l'index dans la liste filtrée ≠ index dans la liste complète.

```python
# FAUX (bug)
for idx, entry in enumerate(filtered):
    self._history_card(entry, idx, ...)  # idx = position dans filtered

# CORRECT
for entry in filtered:
    actual_idx = entries.index(entry)    # position dans entries complète
    self._history_card(entry, actual_idx, ...)
```

### 5.7 Coordonnées AppKit — y=0 en bas

Dans AppKit (contrairement à iOS/SwiftUI), y=0 est en bas et augmente vers le haut. Lors du positionnement d'éléments dans un conteneur de hauteur `H` :

```python
# Élément en haut du conteneur
lbl = NSMakeRect(x, H - 30, width, 20)   # 30px depuis le haut

# Empiler vers le bas
y = H - 60
for item in items:
    row = NSMakeRect(x, y, width, 40)
    y -= 50   # descendre
```

### 5.8 Boutons stylisés — pattern CALayer fiable

```python
def _ghost_btn(self, title, frame, callback, danger=False, font_size=11):
    btn = NSButton.alloc().initWithFrame_(frame)
    btn.setWantsLayer_(True)
    btn.layer().setBackgroundColor_(NSColor.clearColor().CGColor())
    btn.layer().setCornerRadius_(4)
    btn.layer().setBorderWidth_(0.5)
    color = _DANGER if danger else _TEXT_MUTED
    btn.layer().setBorderColor_(color.CGColor())
    btn.setBordered_(False)
    btn.setAttributedTitle_(_attr(title, _regular(font_size), color))
    h = self._keep(_ActionHelper.alloc().initWithCallback_(callback))
    btn.setTarget_(h)
    btn.setAction_(objc.selector(h.action_, signature=b"v@:@"))
    return btn
```

**Attention** : `_ActionHelper` doit être retenu en vie via `self._keep()` (append dans `self._helpers`). Sans ça, Python garbage-collect le delegate et le bouton ne répond plus.

---

## 6. Design System

### Palette
```python
_BG        = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.039, 0.039, 0.039, 1)  # #0A0A0A
_SURFACE   = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.067, 0.067, 0.067, 1)  # #111111
_SURFACE_2 = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.098, 0.098, 0.098, 1)  # #191919
_BORDER    = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.133, 0.133, 0.133, 1)  # #222222
_BORDER_LIGHT = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.180, 0.180, 0.180, 1)  # #2D2D2D
_TEXT      = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.980, 0.980, 0.973, 1)  # #FAFAF8
_TEXT_MUTED= NSColor.colorWithCalibratedRed_green_blue_alpha_(0.400, 0.400, 0.400, 1)  # #666666
_TEXT_DIM  = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.267, 0.267, 0.267, 1)  # #444444
_ACCENT    = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.878, 0.098, 0.098, 1)  # #E01919
_DANGER    = NSColor.colorWithCalibratedRed_green_blue_alpha_(1.000, 0.350, 0.350, 1)  # #FF5959
```

### Typography
```python
def _mono(size, weight=0.0):
    return NSFont.monospacedSystemFontOfSize_weight_(size, weight)  # SF Mono

def _bold(size):    return NSFont.boldSystemFontOfSize_(size)
def _regular(size): return NSFont.systemFontOfSize_(size)
```

### Fenêtre principale
- Taille : 640×760, min 520×580
- `setTitlebarAppearsTransparent_(True)` + `setBackgroundColor_(_BG)`
- Chrome : carré rouge 8×8 + titre bold 16pt + tab bar custom 3 onglets
- Indicateur tab actif : NSView 2px rouge repositionné par `_update_tab_visual()`

### Tab Settings — scroll obligatoire
Le contenu dépasse la hauteur disponible (~640px). Pattern :
```python
PANEL_H = 840
sv = self._scrollview(NSMakeRect(0, 0, W, scroll_h))
panel = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, W, PANEL_H))
real_ca, self._content_area = self._content_area, panel  # swap temporaire
H = PANEL_H
# ... ajouter tout le contenu normalement ...
self._content_area = real_ca
sv.setDocumentView_(panel)
real_ca.addSubview_(sv)
```

---

## 7. Modules détaillés

### constants.py
```python
SAMPLE_RATE = 16000          # Whisper attend 16kHz
CHANNELS = 1                 # Mono
AUDIO_DTYPE = "float32"
CHUNK_SIZE = 1024            # ~64ms
MIN_RECORDING_DURATION = 0.3 # Ignorer < 0.3s (évite hallucinations)
CHUNK_INTERVAL = 90          # Auto-paste toutes les 90s

DEFAULT_MODEL = "mlx-community/whisper-large-v3-turbo"
AVAILABLE_MODELS = {
    "tiny":           ("mlx-community/whisper-tiny",                   "~80 MB",  "Rapide, qualite basique"),
    "small":          ("mlx-community/whisper-small",                  "~500 MB", "Bon compromis"),
    "distil-large-v3":("mlx-community/distil-whisper-large-v3",       "~1 GB",   "Rapide + haute qualite"),
    "large-v3-turbo": ("mlx-community/whisper-large-v3-turbo",        "~1.5 GB", "Meilleure qualite"),
}

CONFIG_DIR = os.path.expanduser("~/.config/sqwr-dictate")
```

### hotkey.py — Double-tap logic

```
Premier tap rapide (< 0.3s) :
  key_down → on_activate() [recording démarre]
  key_up   → on_deactivate() [recording stoppe, transcription < MIN → ignorée]
              last_quick_tap = now

Deuxième tap rapide (< 0.4s après premier) :
  key_down → on_activate() [recording démarre à nouveau]
  key_up   → double-tap détecté → state = "recording_toggle" [recording continue]

Troisième tap (n'importe quand) :
  key_up   → on_deactivate() [recording stoppe, transcription normale]
```

Détection : `NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSFlagsChangedMask, handler)`. Écoute uniquement les changements de modificateurs, pas les frappes normales.

### paster.py — Cycle clipboard

```
1. pbpaste  → sauvegarder clipboard original
2. pbcopy   → mettre le texte transcrit
3. sleep(0.05)
4. CGEventCreateKeyboardEvent(None, 0x09, True/False) → Cmd+V
   Fallback : osascript keystroke "v" using command down
5. sleep(0.15)
6. pbcopy   → restaurer clipboard original
```

### formatter.py — Commandes vocales reconnues

| Dit | Résultat |
|-----|----------|
| "nouvelle ligne" / "à la ligne" | `\n` |
| "nouveau paragraphe" | `\n\n` |
| "point 1", "point 2" | `\n1. `, `\n2. ` |
| "numéro 1" | `\n1. ` |
| "premièrement", "deuxièmement"... | `\n1. `, `\n2. ` |
| "primo", "secundo", "tertio" | `\n1. `, `\n2. `, `\n3. ` |

### Filtres hallucinations Whisper

```python
_HALLUCINATION_PATTERNS = [
    r"(?i)^sous[- ]?titr",
    r"(?i)^merci d'avoir regard",
    r"(?i)^abonnez[- ]vous",
    r"(?i)^music$",
    r"(?i)^\[.*\]$",
    r"(?i)^thank you for watching",
    r"(?i)^you$",
    r"(?i)^\.+$",
    r"(?i)^♪",
]
```

---

## 8. Setup de zéro

### Prérequis
- Mac Apple Silicon (M1/M2/M3/M4)
- Python 3.13 installé : `brew install python@3.13`
- Xcode Command Line Tools : `xcode-select --install`

### Installation

```bash
# 1. Créer le projet
mkdir sqwr-dictate && cd sqwr-dictate
mkdir -p src/sqwr_dictate icons

# 2. Virtualenv
python3.13 -m venv .venv

# 3. Installer les dépendances (SANS activer le venv — run.sh gère le PYTHONPATH)
.venv/bin/pip install rumps sounddevice mlx-whisper mlx numpy \
  pyobjc-framework-Cocoa pyobjc-framework-Quartz \
  pyobjc-framework-AVFoundation pyobjc-framework-ApplicationServices

# 4. run.sh (lancement terminal)
cat > run.sh << 'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$DIR/src:$DIR/.venv/lib/python3.13/site-packages"
python3.13 -m sqwr_dictate
EOF
chmod +x run.sh

# 5. Lancer depuis le terminal
bash run.sh

# 6. (Optionnel) Construire l'app Finder
bash build_app.sh
# Puis : System Settings > Privacy & Security > Accessibility
#   → Activer : "Python" + "python3.13" + "sqwr-dictate" (les 3 entrées)
```

> **Important** : `build_app.sh` compile un launcher C arm64 (`launcher.c`) via `clang -arch arm64` et l'installe dans `/Applications/sqwr-dictate.app/Contents/MacOS/`. C'est obligatoire — un script shell ne force pas arm64 quand l'app est lancée depuis le Finder (voir BUG 5).


### Icônes requises (dossier icons/)
- `idle.png` — icône menubar état repos (template noir/blanc 22×22)
- `recording.png` — icône menubar enregistrement
- `transcribing.png` — icône menubar transcription
- `error.png` — icône menubar erreur
- `app_icon.png` — icône Dock (512×512 recommandé)

> Template images : fond transparent, dessin noir. macOS applique automatiquement la couleur selon le thème clair/sombre.

---

## 9. Bugs connus et solutions

### BUG 1 : `_MainThreadInvoker is overriding existing Objective-C class`
**Symptôme** : crash immédiat au démarrage, crash.log écrit.
**Cause** : deux modules définissent une sous-classe NSObject avec le même nom.
**Solution** : vérifier que chaque nom de classe NSObject est unique dans tout le projet. Ne jamais copier-coller une classe NSObject entre modules — importer depuis le module d'origine.

### BUG 2 : __pycache__ stale — l'ancienne version tourne
**Symptôme** : un fix appliqué ne prend pas effet, la traceback montre un numéro de ligne qui ne correspond pas au source actuel.
**Cause** : le `.pyc` compilé a un timestamp plus récent que le source modifié (race condition de timestamp, souvent à la même seconde).
**Solution** : forcer la recompilation en modifiant le fichier (ajouter `# noqa` au début) pour mettre à jour son mtime.
**Diagnostic** : comparer `ls -la __pycache__/app.cpython-313.pyc` vs `stat app.py` — si le pyc est plus récent, c'est lui qui tourne.

### BUG 3 : PID file zombie bloque le lancement
**Symptôme** : l'app ne démarre pas, pas de crash log, le PID file contient un PID de processus mort ou orphelin.
**Cause** : un processus de test lancé en arrière-plan ou un crash sans cleanup du PID file.
**Solution** : écrire un PID inexistant dans `~/.config/sqwr-dictate/sqwr-dictate.pid` (ex: `99999`), puis relancer.

### BUG 4 : Durée absurde (~56 ans) dans les logs
**Symptôme** : `stop_recording — duration=1772902619.94s`
**Cause** : `_recording_start = 0` (jamais initialisé), `stop_recording` appelé sans `start_recording` correspondant (modèle pas chargé).
**Solution** : flag `_is_recording: bool = False`, guard en début de `stop_recording_and_transcribe`.

### BUG 5 : .app lance en x86_64 (Rosetta) — ImportError numpy architecture
**Symptôme** : `ImportError: dlopen(...numpy...have 'arm64', need 'x86_64')` au démarrage depuis Finder.
**Cause** : quand le launcher dans `Contents/MacOS/` est un script shell, macOS lance `/bin/bash` (binaire universel) sans respecter `arch -arm64` ni `LSRequiresNativeExecution`. Le venv numpy est arm64-only → incompatible avec Python x86_64.
**Solution** : remplacer le script shell par un binaire Mach-O arm64 compilé :
```bash
# launcher.c
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char *argv[]) {
    setenv("PYTHONPATH", "/path/to/src:/path/to/venv/site-packages", 1);
    char *args[] = { "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13",
                     "-m", "sqwr_dictate", NULL };
    execv(args[0], args);
    return 1;
}
# Compiler :
clang -arch arm64 -o Contents/MacOS/sqwr-dictate launcher.c
```
macOS respecte l'architecture d'un binaire Mach-O → force arm64.
`build_app.sh` fait tout ça automatiquement.
Après chaque rebuild : `xattr -cr /Applications/sqwr-dictate.app`

### BUG 6 : Abort trap: 6 (SIGABRT) pendant le paste
**Symptôme** : crash C-level après `[sqwr] pasting...`, pas de crash.log mis à jour (SIGABRT bypass Python).
**Cause** : `CGEventCreateKeyboardEvent` retourne None pour le key-up, puis `CGEventSetFlags(None, ...)` crash au niveau C.
**Solution** : vérifier que `event_up is not None` avant `CGEventSetFlags`. Voir `paster.py`.

### BUG 7 : ObjCPointerWarning sur CGColor
**Symptôme** : `ObjCPointerWarning: PyObjCPointer created: at 0x... of type ^{CGColor=}`
**Cause** : PyObjC ne sait pas wrapper le type opaque `CGColorRef` retourné par `.CGColor()`.
**Impact** : **aucun** — warning purement cosmétique, le code fonctionne correctement.
**Workaround** : `bash run.sh 2>/dev/null` pour masquer les warnings.

### BUG 8b : Boutons ghost/custom non interactifs
**Symptôme** : bouton visible mais ne répond pas au clic.
**Cause** : le delegate `_ActionHelper` a été garbage-collecté par Python.
**Solution** : toujours retenir le helper via `self._keep(helper)` qui l'append dans `self._helpers`.

### BUG 9 : Transcription ne démarre pas
**Symptôme** : modèle chargé, hotkey détectée, mais `start_recording` ignoré.
**Cause** : permission Microphone non accordée, ou sounddevice ne trouve pas de device d'entrée.
**Debug** : `python3.13 -c "import sounddevice; print(sounddevice.query_devices())"` — vérifier qu'un device d'entrée existe.

### BUG 10 : Paste ne fonctionne pas dans certaines apps
**Symptôme** : transcription OK, `paste done` dans les logs, mais rien n'est collé.
**Cause** : l'app cible ne supporte pas Cmd+V via CGEvent (ex: apps système), ou la permission Accessibilité n'est pas accordée.
**Solution** : vérifier Réglages Système > Confidentialité > Accessibilité → activer les **3 entrées** : "Python" + "python3.13" + "sqwr-dictate" (le launcher C crée une entrée distincte).

### BUG 11 : Paste colle dans le dashboard sqwr-dictate au lieu de l'app cible
**Symptôme** : la transcription se colle dans le dashboard SQWR au lieu de l'app où l'utilisateur écrivait.
**Cause** : si le dashboard est ouvert, `activateIgnoringOtherApps_(True)` dans `HistoryWindow.show()` donne le focus à sqwr-dictate → `NSWorkspace.frontmostApplication()` retourne sqwr-dictate → paste va au dashboard.
**Solution** : deux protections cumulées :
1. Capturer l'app cible **au moment du key-down** (avant tout changement de focus) dans `start_recording()`.
2. Filtrer sqwr-dictate lui-même : si le bundle ID contient "sqwr", `_target_app = None` et le paste n'essaie pas de réactiver.
3. Ne jamais auto-ouvrir le dashboard au démarrage. L'app démarre silencieusement dans la menubar.
```python
# pipeline.py — start_recording()
from AppKit import NSWorkspace
app = NSWorkspace.sharedWorkspace().frontmostApplication()
bundle_id = app.bundleIdentifier() or ""
if "sqwr" in bundle_id.lower():
    self._target_app = None  # pas de paste si dashboard ouvert
else:
    self._target_app = app   # capturer maintenant, avant tout changement de focus
```

### BUG 12 : Dashboard auto-ouvre au démarrage et vole le focus
**Symptôme** : le dashboard s'ouvre automatiquement au lancement depuis le Finder, et prend le focus de l'app où l'utilisateur était.
**Cause** : plusieurs sources possibles :
- Un `_ActivationObserver` enregistré sur `NSApplicationDidBecomeActiveNotification` appelait `show()`.
- Un `setActivationPolicy_(0)` + `activateIgnoringOtherApps_(True)` dans `_on_startup()` déclenchait la notification.
- Un `main_window.show()` appelé directement dans `_on_startup()`.
**Solution** : supprimer entièrement `_ActivationObserver`. Ne jamais appeler `show()` ni `activateIgnoringOtherApps_(True)` dans `_on_startup()`. Seul le signal SIGUSR1 (seconde instance) doit appeler `show()`.
```python
# app.py — _on_startup() correct
def _on_startup(self, _):
    self._startup_timer.stop()
    print("[sqwr] ready")
# Le dashboard s'ouvre uniquement via le menu "Dashboard" ou SIGUSR1
```

### BUG 13 : SIGSEGV dans libmlx.dylib — crash transcription
**Symptôme** : l'app crash silencieusement pendant la transcription. Crash report (CrashReporter) montre :
```
Thread 8 Crashed: ...
libmlx.dylib ... 0x0000000000000008
```
Adresse 0x8 = NULL+8 = déréférencement de pointeur null dans le moteur MLX.
**Cause** : bug interne dans `mlx-whisper`/`mlx` (pas dans notre code). Probablement déclenché par certaines configurations audio ou états mémoire spécifiques.
**Fréquence** : sporadique — ne se produit pas à chaque transcription.
**Contournement** : relancer l'app depuis le Finder. Si le PID file bloque le démarrage, le resetter :
```bash
echo 99999 > ~/.config/sqwr-dictate/sqwr-dictate.pid
```
**Note** : ce crash ne laisse pas de trace dans `~/.config/sqwr-dictate/crash.log` (SIGSEGV bypass le handler Python). Vérifier dans Console.app ou `/Library/Logs/DiagnosticReports/`.

### BUG 14 : Permissions Accessibilité réinitialisées après rebuild
**Symptôme** : après `bash build_app.sh`, macOS redemande les permissions Accessibilité.
**Cause** : si `build_app.sh` fait un `rm -rf /Applications/sqwr-dictate.app` avant de recréer, TCC (Transparency, Consent, Control) considère l'app comme nouvelle et supprime ses permissions.
**Solution** : `build_app.sh` **ne doit jamais faire de `rm -rf`**. À la place :
```bash
mkdir -p "${MACOS}" "${RESOURCES}"  # crée si absent, ne supprime rien
codesign --force --deep --sign - "${APP_DIR}"  # sign ad-hoc = permissions survivent
```
Un codesign ad-hoc (`--sign -`) suffit pour que macOS retrouve l'app par son bundle ID plutôt que son hash binaire — les permissions TCC persistent.

---

## 10. Persistance des données

Tout est dans `~/.config/sqwr-dictate/` :

```
~/.config/sqwr-dictate/
├── config.json        # Langue, modèle, hotkey, préférences
├── history.json       # Historique des dictées (max 500 entrées)
├── dictionary.json    # Remplacements personnalisés
├── sqwr-dictate.pid   # PID de l'instance active (single-instance)
└── crash.log          # Log du dernier crash (écrasé à chaque crash)
```

Format `history.json` :
```json
[
  {
    "text": "Texte transcrit",
    "timestamp": 1709123456.789,
    "duration": 3.2,
    "language": "fr"
  }
]
```

---

## 11. Commande de diagnostic rapide

Si l'app ne démarre pas, dans cet ordre :

```bash
# 1. Lire le crash log
cat ~/.config/sqwr-dictate/crash.log

# 2. Tester l'import (depuis le dossier du projet)
PYTHONPATH="src:.venv/lib/python3.13/site-packages" python3.13 -c \
  "from sqwr_dictate.app import SqwrDictateApp; print('Import OK')"

# 3. Vérifier le PID file
cat ~/.config/sqwr-dictate/sqwr-dictate.pid
ps -p $(cat ~/.config/sqwr-dictate/sqwr-dictate.pid) 2>/dev/null

# 4. Vérifier les doublons de classes NSObject
grep -r "class.*NSObject" src/sqwr_dictate/

# 5. Lancer avec logs visibles
bash run.sh 2>&1 | grep "\[sqwr\]"
```

---

## 12. Notes importantes pour Claude Code

1. **Ne jamais créer deux sous-classes NSObject avec le même nom**, même dans des modules différents. Exemple : `_MainThreadInvoker` est déjà défini dans `overlay.py` — utiliser un nom unique comme `_PasterCmdVInvoker` dans `paster.py`. Un doublon provoque `objc.error: X is overriding existing Objective-C class` au démarrage.

2. **Ne jamais définir une sous-classe NSObject DANS une fonction** — Objective-C enregistre les classes globalement, la redéfinir à chaque appel de la fonction provoque le même crash dès le 2ème appel. Toujours définir au niveau module.

3. **CGEvent Cmd+V doit être dispatché sur le main thread** — depuis un background thread, `CGEventPost` est silencieusement ignoré. Utiliser `performSelectorOnMainThread_withObject_waitUntilDone_` avec `waitUntilDone=False` + `threading.Event.wait()`.

4. **`AXSelectedText` ment dans les webviews Electron (VS Code)** — retourne succès (err=0) mais n'insère rien. Toujours aussi envoyer CGEvent Cmd+V en parallèle.

5. **Ne jamais utiliser `subprocess.run(["osascript", ...])` pour les keystrokes** — `osascript` est un processus séparé qui a besoin de SA propre permission Accessibility → erreur 1002. Utiliser CGEvent depuis le processus sqwr-dictate.

6. **`NSAppleScript` in-process pour `tell System Events to keystroke`** → erreur 1002 aussi — nécessite la permission Automation (distincte d'Accessibility).

7. **`build_app.sh` doit skipper la recompilation si le binaire existe** — recompiler = nouveau hash binaire = macOS TCC invalide TOUTES les permissions (Accessibility, Microphone). Vérifier avec `strings "${LAUNCHER_BIN}" | grep -q "${SRC_DIR}"` avant de compiler.

8. **Si `AXIsProcessTrusted()` retourne True mais `AXUIElementCopyAttributeValue` retourne `-25211` (`kAXErrorAPIDisabled`)** — l'entrée TCC est stale (binaire recompilé depuis la dernière autorisation). Remède : `tccutil reset Accessibility be.sqwr.dictate` + `AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})`.

9. **`kAXErrorAPIDisabled` (-25211) vs `kAXErrorCannotComplete` (-25204)** — le premier indique permissions invalides, le second indique timeout/app pas répondre. Traiter différemment.

10. **Toute modification UI depuis un background thread** doit passer par `_on_main_thread()`.

11. **Le `__pycache__` peut cacher des bugs** après correction — toujours `find src -name "__pycache__" -exec rm -rf {} +` après modification Python.

12. **Ne pas utiliser `source .venv/bin/activate`** avant `bash run.sh` — le script gère son propre PYTHONPATH.

13. **Attendre le chargement du modèle** avant la première dictée — les logs affichent `[sqwr] ready` quand prêt.

14. **Le modèle `large-v3-turbo`** est recommandé pour le français — 1.5 GB RAM, téléchargé automatiquement depuis HuggingFace au premier lancement.

15. **Ne jamais appeler `show()` ni `activateIgnoringOtherApps_(True)` automatiquement au démarrage** — cela vole le focus de l'app active et casse le paste. Le dashboard doit s'ouvrir uniquement à la demande explicite.

16. **`build_app.sh` ne doit jamais contenir `rm -rf`** — remplacer par `mkdir -p` + codesign ad-hoc pour préserver les permissions TCC.
9. **Capturer l'app cible au key-down** (`NSWorkspace.frontmostApplication()` dans `start_recording()`), pas au moment du paste. Pendant la transcription (~1-2s), le focus peut avoir changé.
