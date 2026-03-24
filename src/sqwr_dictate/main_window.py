"""Main window — SQWR-branded premium desktop experience."""

import subprocess
import threading
from AppKit import (
    NSWindow,
    NSWindowStyleMaskTitled,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskMiniaturizable,
    NSBackingStoreBuffered,
    NSScreen, NSView, NSScrollView, NSTextField, NSButton,
    NSColor, NSFont,
    NSApplication,
    NSOnState, NSOffState, NSSwitchButton,
    NSFontAttributeName, NSForegroundColorAttributeName,
    NSOpenPanel,
)
from Foundation import NSMakeRect, NSObject, NSMakeSize, NSAttributedString
import objc

from .config import Config, save_config
from .constants import AVAILABLE_MODELS
from .dictionary import Dictionary
from .history import DictationHistory, DictationEntry


# ══════════════════════════════════════════════════════════════════════
# SQWR Design Tokens
# ══════════════════════════════════════════════════════════════════════

def _c(r, g, b, a=1.0):
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, a)

# Palette
_BG           = _c(0.039, 0.039, 0.039)    # #0A0A0A  SQWR Black
_SURFACE      = _c(0.067, 0.067, 0.067)    # #111111  Card surface
_SURFACE_2    = _c(0.098, 0.098, 0.098)    # #191919  Raised element
_BORDER       = _c(0.133, 0.133, 0.133)    # #222222  Border
_BORDER_LIGHT = _c(0.180, 0.180, 0.180)    # #2D2D2D  Lighter border
_TEXT         = _c(0.980, 0.980, 0.973)    # #FAFAF8  SQWR White
_TEXT_MUTED   = _c(0.400, 0.400, 0.400)    # #666666  Secondary text
_TEXT_DIM     = _c(0.267, 0.267, 0.267)    # #444444  Inactive / dim
_ACCENT       = _c(0.878, 0.098, 0.098)    # #E01919  SQWR Red
_DANGER       = _c(1.000, 0.350, 0.350)    # #FF5959  Danger text (lighter red)


# ── Typography ────────────────────────────────────────────────────────

def _mono(size, weight=0.0):
    """SF Mono — timestamps, durations, language codes, labels."""
    try:
        return NSFont.monospacedSystemFontOfSize_weight_(size, weight)
    except Exception:
        return NSFont.systemFontOfSize_(size)

def _bold(size):    return NSFont.boldSystemFontOfSize_(size)
def _regular(size): return NSFont.systemFontOfSize_(size)


# ── Attributed string ─────────────────────────────────────────────────

def _attr(text, font, color):
    return NSAttributedString.alloc().initWithString_attributes_(
        text, {NSFontAttributeName: font, NSForegroundColorAttributeName: color},
    )


# ══════════════════════════════════════════════════════════════════════
# ObjC delegates
# ══════════════════════════════════════════════════════════════════════

class _WindowDelegate(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_WindowDelegate, self).init()
        self._owner = owner
        return self

    def windowShouldClose_(self, sender):
        sender.orderOut_(None)
        return False


class _ActionHelper(NSObject):
    def initWithCallback_(self, callback):
        self = objc.super(_ActionHelper, self).init()
        self._callback = callback
        return self

    def action_(self, sender):
        self._callback(sender)


class _CopyHelper(NSObject):
    def initWithText_(self, text):
        self = objc.super(_CopyHelper, self).init()
        self._text = text
        return self

    def copy_(self, sender):
        proc = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
        proc.communicate(self._text.encode("utf-8"))
        sender.setAttributedTitle_(_attr("✓", _bold(11), _TEXT))
        def _reset():
            try:
                from .overlay import _on_main_thread
                _on_main_thread(lambda: sender.setAttributedTitle_(_attr("Copier", _bold(11), _TEXT)))
            except Exception:
                pass
        threading.Timer(1.2, _reset).start()


class _FlippedView(NSView):
    _flipped = False
    def isFlipped(self):    return self._flipped
    def setFlipped_(self, v): self._flipped = v


# ══════════════════════════════════════════════════════════════════════
# HistoryWindow
# ══════════════════════════════════════════════════════════════════════

class HistoryWindow:
    """SQWR-branded main dashboard: History · Dictionary · Settings."""

    TAB_HISTORY    = 0
    TAB_DICTIONARY = 1
    TAB_SETTINGS   = 2
    _TABS = ["Historique", "Dictionnaire", "Réglages"]

    def __init__(self, history: DictationHistory, config: Config = None, dictionary: Dictionary = None,
                 on_import_audio=None):
        self._history    = history
        self._config     = config
        self._dictionary = dictionary or Dictionary()
        self._on_import_audio = on_import_audio  # pipeline.transcribe_file
        self._window     = None
        self._content_area  = None
        self._current_tab   = self.TAB_HISTORY
        self._helpers       = []
        self._permanent_helpers = []
        self._search_text   = ""

        # Tab bar state
        self._tab_btns      = []   # [(NSButton, x, width), ...]
        self._tab_indicator = None  # red underline

        self._setup()

    # ── Window / Chrome ───────────────────────────────────────────────

    def _setup(self):
        screen = NSScreen.mainScreen().frame()
        W, H   = 640, 760
        x = (screen.size.width  - W) / 2
        y = (screen.size.height - H) / 2

        style = (
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskResizable
            | NSWindowStyleMaskMiniaturizable
        )
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, W, H), style, NSBackingStoreBuffered, False,
        )
        self._window.setTitle_("sqwr-dictate")
        self._window.setMinSize_(NSMakeSize(520, 580))
        self._window.setBackgroundColor_(_BG)
        self._window.setTitlebarAppearsTransparent_(True)

        d = _WindowDelegate.alloc().initWithOwner_(self)
        self._window.setDelegate_(d)
        self._permanent_helpers.append(d)

        cv = self._window.contentView()
        cW = cv.frame().size.width
        cH = cv.frame().size.height
        self._build_chrome(cv, cW, cH)

    def _build_chrome(self, cv, W, H):
        """Permanent chrome: red square · title · custom tab bar."""

        # ── SQWR red square mark ──
        sq = NSView.alloc().initWithFrame_(NSMakeRect(24, H - 40, 8, 8))
        sq.setWantsLayer_(True)
        sq.layer().setBackgroundColor_(_ACCENT.CGColor())
        cv.addSubview_(sq)

        # ── Title ──
        title_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(40, H - 46, 280, 22))
        title_tf.setAttributedStringValue_(_attr("sqwr-dictate", _bold(16), _TEXT))
        title_tf.setBezeled_(False)
        title_tf.setDrawsBackground_(False)
        title_tf.setEditable_(False)
        title_tf.setSelectable_(False)
        cv.addSubview_(title_tf)

        # ── Custom tab bar ──
        tab_widths = [108, 122, 100]
        tab_y      = H - 76
        tx         = 24
        self._tab_btns = []

        for i, (lbl, tw) in enumerate(zip(self._TABS, tab_widths)):
            active = (i == self._current_tab)
            btn = NSButton.alloc().initWithFrame_(NSMakeRect(tx, tab_y, tw, 22))
            btn.setBordered_(False)
            btn.setButtonType_(1)
            btn.setAttributedTitle_(_attr(
                lbl,
                _bold(13) if active else _regular(13),
                _TEXT if active else _TEXT_DIM,
            ))
            h = _ActionHelper.alloc().initWithCallback_(lambda s, idx=i: self._on_tab_click(idx))
            btn.setTarget_(h)
            btn.setAction_(objc.selector(h.action_, signature=b"v@:@"))
            self._permanent_helpers.append(h)
            cv.addSubview_(btn)
            self._tab_btns.append((btn, tx, tw))
            tx += tw + 20

        # Red underline indicator
        ax, aw = self._tab_btns[self._current_tab][1], self._tab_btns[self._current_tab][2]
        self._tab_indicator = NSView.alloc().initWithFrame_(NSMakeRect(ax, tab_y - 5, aw, 2))
        self._tab_indicator.setWantsLayer_(True)
        self._tab_indicator.layer().setBackgroundColor_(_ACCENT.CGColor())
        cv.addSubview_(self._tab_indicator)

        # Horizontal separator
        sep = NSView.alloc().initWithFrame_(NSMakeRect(0, tab_y - 10, W, 1))
        sep.setWantsLayer_(True)
        sep.layer().setBackgroundColor_(_BORDER.CGColor())
        cv.addSubview_(sep)

        # Content area (below chrome)
        content_top = tab_y - 12
        self._content_area = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, W, content_top))
        cv.addSubview_(self._content_area)
        self._content_top = content_top

    # ── Public API ────────────────────────────────────────────────────

    def show(self):
        self._rebuild_current_tab()
        self._window.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def refresh(self):
        # Skip if window is hidden — avoids needless rebuilds (and AppKit reentrancy risk)
        if not self._window.isVisible():
            return
        if self._current_tab == self.TAB_HISTORY:
            self._build_history_tab()

    def set_config(self, config: Config):
        self._config = config

    # ── Tab switching ─────────────────────────────────────────────────

    def _on_tab_click(self, idx):
        if idx != self._current_tab:
            self._current_tab = idx
            self._update_tab_visual()
            self._rebuild_current_tab()

    def _update_tab_visual(self):
        for i, (btn, x, w) in enumerate(self._tab_btns):
            active = (i == self._current_tab)
            btn.setAttributedTitle_(_attr(
                self._TABS[i],
                _bold(13) if active else _regular(13),
                _TEXT if active else _TEXT_DIM,
            ))
        if self._tab_indicator:
            ax, aw = self._tab_btns[self._current_tab][1], self._tab_btns[self._current_tab][2]
            f = self._tab_indicator.frame()
            self._tab_indicator.setFrame_(NSMakeRect(ax, f.origin.y, aw, f.size.height))

    def _rebuild_current_tab(self):
        {
            self.TAB_HISTORY:    self._build_history_tab,
            self.TAB_DICTIONARY: self._build_dictionary_tab,
            self.TAB_SETTINGS:   self._build_settings_tab,
        }[self._current_tab]()

    def _clear_content(self):
        self._prev_helpers = list(self._helpers)
        self._helpers = []
        # Remove only the children — keep _content_area itself in the hierarchy.
        # Replacing _content_area (removeFromSuperview + addSubview) while AppKit's
        # CA::Transaction commit is running a constraint pass causes
        # _enumeratingSubviewsCount to overflow (SIGABRT).
        for subview in list(self._content_area.subviews()):
            subview.removeFromSuperview()

    def _keep(self, h):
        self._helpers.append(h)
        return h

    # ══════════════════════════════════════════════
    # TAB 1 — HISTORIQUE
    # ══════════════════════════════════════════════

    def _build_history_tab(self):
        self._clear_content()
        W = self._content_area.frame().size.width
        H = self._content_top
        entries = self._history.entries

        # ── Stats row ──────────────────────────────
        count       = len(entries)
        total_secs  = sum(e.duration for e in entries)
        total_words = self._history.total_words
        mins, secs  = divmod(int(total_secs), 60)
        time_str    = f"{mins}m {secs:02d}s" if mins > 0 else f"{secs}s"

        stat_data = [(str(count), "dictées"), (time_str, "durée totale"), (str(total_words), "mots")]
        sw = (W - 48 - 2 * 10) / 3
        sy = H - 68

        for i, (val, lbl) in enumerate(stat_data):
            sx  = 24 + i * (sw + 10)
            box = self._box(NSMakeRect(sx, sy, sw, 52))
            box.addSubview_(self._lbl(NSMakeRect(14, 25, sw - 28, 20), val, _bold(18), _TEXT))
            box.addSubview_(self._lbl(NSMakeRect(14,  8, sw - 28, 13), lbl, _mono(10), _TEXT_MUTED))
            self._content_area.addSubview_(box)

        # ── Search + clear ─────────────────────────
        sy2 = sy - 44
        search = NSTextField.alloc().initWithFrame_(NSMakeRect(24, sy2, W - 112, 28))
        search.setPlaceholderString_("Rechercher...")
        search.setFont_(_regular(13))
        search.setTextColor_(_TEXT)
        search.setBackgroundColor_(_SURFACE)
        search.setFocusRingType_(1)
        if self._search_text:
            search.setStringValue_(self._search_text)
        sh = self._keep(_ActionHelper.alloc().initWithCallback_(self._on_search))
        search.setTarget_(sh)
        search.setAction_(objc.selector(sh.action_, signature=b"v@:@"))
        self._content_area.addSubview_(search)

        self._content_area.addSubview_(
            self._ghost_btn("Effacer", NSMakeRect(W - 80, sy2, 62, 28), self._on_clear)
        )

        # ── Import audio ───────────────────────────
        sy3 = sy2 - 36
        self._content_area.addSubview_(
            self._ghost_btn(
                "Importer un fichier audio  ↑",
                NSMakeRect(24, sy3, W - 48, 28),
                self._open_audio_file,
            )
        )

        # ── Scroll list ────────────────────────────
        scroll_top = sy3 - 10
        sv = self._scrollview(NSMakeRect(0, 0, W, scroll_top))
        container = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, W, scroll_top))
        container.setFlipped_(True)

        filtered = entries
        if self._search_text:
            q = self._search_text.lower()
            filtered = [e for e in entries if q in e.text.lower()]

        if not filtered:
            msg = "Aucune dictée" if not entries else "Aucun résultat"
            hint = self._lbl(
                NSMakeRect(24, 60, W - 48, 60),
                f"{msg}\n\nMaintiens Right Option pour dicter",
                _regular(14), _TEXT_DIM,
            )
            hint.setAlignment_(1)
            container.addSubview_(hint)
            container.setFrameSize_(NSMakeSize(W, 200))
        else:
            y = 12
            last_day = None
            for entry in filtered:
                # Use actual index in full entries list (not filtered index)
                actual_idx = entries.index(entry)
                day = entry.day_label
                if day != last_day:
                    container.addSubview_(self._lbl(
                        NSMakeRect(24, y, W - 48, 16),
                        day.upper(), _mono(10, 0.3), _TEXT_DIM,
                    ))
                    y += 24
                    last_day = day
                card = self._history_card(entry, actual_idx, y, W)
                container.addSubview_(card)
                y += card.frame().size.height + 8
            container.setFrameSize_(NSMakeSize(W, max(y + 16, scroll_top)))

        sv.setDocumentView_(container)
        self._content_area.addSubview_(sv)

    def _history_card(self, entry, index, y, width):
        card_w = width - 48
        text   = entry.text
        cpl    = max(1, int(card_w / 7.3))
        lines  = max(1, len(text) // cpl + 1)
        text_h = lines * 17
        card_h = text_h + 52

        card = self._box(NSMakeRect(24, y, card_w, card_h), border=True)

        # Accent dot
        dot = NSView.alloc().initWithFrame_(NSMakeRect(14, card_h - 23, 5, 5))
        dot.setWantsLayer_(True)
        dot.layer().setBackgroundColor_(_ACCENT.CGColor())
        dot.layer().setCornerRadius_(2.5)
        card.addSubview_(dot)

        # Meta: time · duration · language
        meta = f"{entry.time_str}  ·  {entry.duration_str}  ·  {entry.language.upper()}"
        card.addSubview_(self._lbl(
            NSMakeRect(26, card_h - 27, card_w - 180, 16), meta, _mono(10), _TEXT_MUTED,
        ))

        # Copy button — SQWR red
        ch = self._keep(_CopyHelper.alloc().initWithText_(entry.text))
        copy_btn = NSButton.alloc().initWithFrame_(NSMakeRect(card_w - 140, card_h - 31, 64, 22))
        copy_btn.setWantsLayer_(True)
        copy_btn.layer().setBackgroundColor_(_ACCENT.CGColor())
        copy_btn.layer().setCornerRadius_(4)
        copy_btn.setBordered_(False)
        copy_btn.setAttributedTitle_(_attr("Copier", _bold(11), _TEXT))
        copy_btn.setTarget_(ch)
        copy_btn.setAction_(objc.selector(ch.copy_, signature=b"v@:@"))
        card.addSubview_(copy_btn)

        # Delete button — ghost danger
        card.addSubview_(self._ghost_btn(
            "Supp.",
            NSMakeRect(card_w - 68, card_h - 31, 52, 22),
            lambda s, i=index: self._delete_entry(i),
            danger=True,
        ))

        # Transcript text
        tf = NSTextField.alloc().initWithFrame_(NSMakeRect(14, 8, card_w - 28, text_h + 6))
        tf.setStringValue_(text)
        tf.setBezeled_(False)
        tf.setDrawsBackground_(False)
        tf.setEditable_(False)
        tf.setSelectable_(True)
        tf.setTextColor_(_TEXT)
        tf.setFont_(_regular(13))
        tf.setLineBreakMode_(0)
        card.addSubview_(tf)

        return card

    def _on_search(self, sender):
        self._search_text = sender.stringValue()
        self._build_history_tab()

    def _on_clear(self, sender):
        self._history.clear()
        self._search_text = ""
        self._build_history_tab()

    def _delete_entry(self, index):
        self._history.delete(index)
        self._build_history_tab()

    # ══════════════════════════════════════════════
    # TAB 2 — DICTIONNAIRE
    # ══════════════════════════════════════════════

    def _build_dictionary_tab(self):
        self._clear_content()
        W = self._content_area.frame().size.width
        H = self._content_top

        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, H - 38, 300, 22), "Dictionnaire", _bold(16), _TEXT,
        ))
        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, H - 58, W - 48, 14),
            "Corrige automatiquement les mots mal transcrits par Whisper.",
            _regular(12), _TEXT_MUTED,
        ))

        # ── Add form ───────────────────────────────
        form_y = H - 104
        form_w = W - 48
        form   = self._box(NSMakeRect(24, form_y, form_w, 40))
        fld_w  = (form_w - 120) // 2

        self._dict_trigger = NSTextField.alloc().initWithFrame_(NSMakeRect(12, 8, fld_w, 24))
        self._dict_trigger.setPlaceholderString_("Whisper écrit...")
        self._dict_trigger.setFont_(_regular(13))
        self._dict_trigger.setTextColor_(_TEXT)
        self._dict_trigger.setBackgroundColor_(_SURFACE_2)
        form.addSubview_(self._dict_trigger)

        arr_x = 12 + fld_w + 4
        form.addSubview_(self._lbl(NSMakeRect(arr_x, 10, 22, 20), "→", _regular(13), _TEXT_DIM))

        rep_x = arr_x + 26
        self._dict_replace = NSTextField.alloc().initWithFrame_(NSMakeRect(rep_x, 8, fld_w, 24))
        self._dict_replace.setPlaceholderString_("Remplacer par...")
        self._dict_replace.setFont_(_regular(13))
        self._dict_replace.setTextColor_(_TEXT)
        self._dict_replace.setBackgroundColor_(_SURFACE_2)
        form.addSubview_(self._dict_replace)

        add_x   = rep_x + fld_w + 8
        add_btn = NSButton.alloc().initWithFrame_(NSMakeRect(add_x, 8, 64, 24))
        add_btn.setWantsLayer_(True)
        add_btn.layer().setBackgroundColor_(_ACCENT.CGColor())
        add_btn.layer().setCornerRadius_(4)
        add_btn.setBordered_(False)
        add_btn.setAttributedTitle_(_attr("Ajouter", _bold(11), _TEXT))
        ah = self._keep(_ActionHelper.alloc().initWithCallback_(self._on_dict_add))
        add_btn.setTarget_(ah)
        add_btn.setAction_(objc.selector(ah.action_, signature=b"v@:@"))
        form.addSubview_(add_btn)
        self._content_area.addSubview_(form)

        # ── List ───────────────────────────────────
        scroll_top = form_y - 12
        sv = self._scrollview(NSMakeRect(0, 0, W, scroll_top))
        container = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, W, scroll_top))
        container.setFlipped_(True)

        replacements = self._dictionary.replacements
        if not replacements:
            e = self._lbl(
                NSMakeRect(24, 60, W - 48, 60),
                "Aucun remplacement\n\nEx : \"easy co\" → \"izzico\"",
                _regular(14), _TEXT_DIM,
            )
            e.setAlignment_(1)
            container.addSubview_(e)
            container.setFrameSize_(NSMakeSize(W, 200))
        else:
            y = 12
            for trigger, replacement in sorted(replacements.items()):
                row = self._dict_row(trigger, replacement, y, W)
                container.addSubview_(row)
                y += 44
            container.setFrameSize_(NSMakeSize(W, max(y + 12, scroll_top)))

        sv.setDocumentView_(container)
        self._content_area.addSubview_(sv)

    def _dict_row(self, trigger, replacement, y, width):
        row_w = width - 48
        row   = self._box(NSMakeRect(24, y, row_w, 38), border=True)
        row.addSubview_(self._lbl(NSMakeRect(14,  9, 160, 20), trigger,     _mono(12),  _TEXT_MUTED))
        row.addSubview_(self._lbl(NSMakeRect(180, 9,  22, 20), "→",         _regular(13), _TEXT_DIM))
        row.addSubview_(self._lbl(NSMakeRect(208, 9, row_w - 288, 20), replacement, _bold(13), _TEXT))
        row.addSubview_(self._ghost_btn(
            "Retirer", NSMakeRect(row_w - 70, 8, 58, 22),
            lambda s, t=trigger: self._dict_remove(t),
            danger=True,
        ))
        return row

    def _on_dict_add(self, sender):
        t = self._dict_trigger.stringValue().strip()
        r = self._dict_replace.stringValue().strip()
        if t and r:
            self._dictionary.add(t, r)
            self._build_dictionary_tab()

    def _dict_remove(self, trigger):
        self._dictionary.remove(trigger)
        self._build_dictionary_tab()

    # ══════════════════════════════════════════════
    # TAB 3 — RÉGLAGES
    # ══════════════════════════════════════════════

    def _build_settings_tab(self):
        self._clear_content()
        W        = self._content_area.frame().size.width
        scroll_h = self._content_top

        # Wrap in scroll view so content doesn't overflow
        PANEL_H = 840
        sv    = self._scrollview(NSMakeRect(0, 0, W, scroll_h))
        panel = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, W, PANEL_H))

        # Temporarily point _content_area to the tall panel
        real_ca, self._content_area = self._content_area, panel
        H = PANEL_H

        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, H - 38, 300, 22), "Réglages", _bold(16), _TEXT,
        ))

        y = H - 66

        # ── Général ────────────────────────────────
        y = self._section_hdr("GÉNÉRAL", y, W)

        primary_lang   = (self._config.language.upper()           if self._config else "FR")
        secondary_lang = (self._config.secondary_language.upper() if self._config else "EN")

        y = self._info_row("Raccourci principal",  f"Right Option → {primary_lang}", y, W)
        y = self._info_row("Raccourci secondaire", f"Left Option → {secondary_lang}",  y, W)
        y = self._lang_row("Langue principale",  primary_lang,   y, W, primary=True)
        y = self._lang_row("Langue secondaire",  secondary_lang, y, W, primary=False)

        y -= 8

        # ── Transcription ──────────────────────────
        y = self._section_hdr("TRANSCRIPTION", y, W)
        y = self._model_selector(y, W)

        y -= 8

        # ── Système ────────────────────────────────
        y = self._section_hdr("SYSTÈME", y, W)

        sound_on = (self._config.sound_effects   if self._config else True)
        login_on = (self._config.launch_at_login if self._config else False)

        y = self._toggle_row("Sons de dictation",    "Feedback sonore début/fin enregistrement",
                             sound_on, self._on_toggle_sound, y, W)
        y = self._toggle_row("Lancer au démarrage",  "Ouvrir sqwr-dictate au login",
                             login_on, self._on_toggle_login, y, W)

        y -= 8

        # ── Données ────────────────────────────────
        y = self._section_hdr("DONNÉES", y, W)

        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, y - 42, W - 48, 36),
            "100% local — aucune donnée ne quitte votre Mac.\n"
            "Transcription et historique restent sur la machine.",
            _regular(12), _TEXT_MUTED,
        ))
        y -= 56

        self._content_area.addSubview_(self._ghost_btn(
            "Supprimer tout l'historique",
            NSMakeRect(24, y, 196, 28),
            self._on_delete_all,
            danger=True,
        ))

        # Version footer
        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, y - 40, W - 48, 14),
            "sqwr-dictate v1.0.0 · 100% local · MLX Whisper on Apple Silicon",
            _mono(10), _TEXT_DIM,
        ))

        # Restore real content area and show scroll view
        self._content_area = real_ca
        sv.setDocumentView_(panel)
        real_ca.addSubview_(sv)

    # ── Settings sub-components ───────────────────────────────────────

    def _section_hdr(self, text, y, W):
        """Uppercase mono label + 1px separator line."""
        self._content_area.addSubview_(self._lbl(
            NSMakeRect(24, y, W - 48, 14), text, _mono(10, 0.3), _TEXT_DIM,
        ))
        line = NSView.alloc().initWithFrame_(NSMakeRect(24, y - 6, W - 48, 1))
        line.setWantsLayer_(True)
        line.layer().setBackgroundColor_(_BORDER.CGColor())
        self._content_area.addSubview_(line)
        return y - 14

    def _info_row(self, title, value, y, W):
        row_y = y - 40
        row   = self._box(NSMakeRect(24, row_y, W - 48, 36))
        row.addSubview_(self._lbl(NSMakeRect(14, 9, 220, 18), title, _regular(13), _TEXT))
        vl = self._lbl(NSMakeRect(W - 296, 9, 220, 18), value, _mono(12), _TEXT_MUTED)
        vl.setAlignment_(2)
        row.addSubview_(vl)
        self._content_area.addSubview_(row)
        return row_y - 4

    def _lang_row(self, title, current, y, W, primary=True):
        row_y = y - 40
        row   = self._box(NSMakeRect(24, row_y, W - 48, 36))
        row.addSubview_(self._lbl(NSMakeRect(14, 9, 180, 18), title, _regular(13), _TEXT))

        langs   = ["FR", "EN", "ES", "DE", "IT", "NL", "PT"]
        bw, gap = 32, 4
        total_w = len(langs) * (bw + gap) - gap
        start_x = W - 48 - 14 - total_w

        for i, lang in enumerate(langs):
            bx     = start_x + i * (bw + gap)
            active = (lang == current)
            b = NSButton.alloc().initWithFrame_(NSMakeRect(bx, 6, bw, 24))
            b.setWantsLayer_(True)
            b.layer().setCornerRadius_(4)
            b.setBordered_(False)
            if active:
                b.layer().setBackgroundColor_(_ACCENT.CGColor())
                b.setAttributedTitle_(_attr(lang, _bold(10), _TEXT))
                b.setEnabled_(False)
            else:
                b.layer().setBackgroundColor_(_SURFACE_2.CGColor())
                b.layer().setBorderWidth_(0.5)
                b.layer().setBorderColor_(_BORDER_LIGHT.CGColor())
                b.setAttributedTitle_(_attr(lang, _regular(10), _TEXT_MUTED))
                h = self._keep(_ActionHelper.alloc().initWithCallback_(
                    lambda s, l=lang.lower(), p=primary: self._on_lang_change(l, p)
                ))
                b.setTarget_(h)
                b.setAction_(objc.selector(h.action_, signature=b"v@:@"))
            row.addSubview_(b)

        self._content_area.addSubview_(row)
        return row_y - 4

    def _toggle_row(self, title, subtitle, is_on, callback, y, W):
        row_y = y - 50
        row   = self._box(NSMakeRect(24, row_y, W - 48, 46))
        row.addSubview_(self._lbl(NSMakeRect(14, 24, W - 140, 16), title,    _regular(13), _TEXT))
        row.addSubview_(self._lbl(NSMakeRect(14,  7, W - 140, 13), subtitle, _regular(11), _TEXT_MUTED))

        toggle = NSButton.alloc().initWithFrame_(NSMakeRect(W - 108, 12, 44, 22))
        toggle.setButtonType_(NSSwitchButton)
        toggle.setTitle_("")
        toggle.setState_(NSOnState if is_on else NSOffState)
        th = self._keep(_ActionHelper.alloc().initWithCallback_(
            lambda s, cb=callback: cb(s.state() == NSOnState)
        ))
        toggle.setTarget_(th)
        toggle.setAction_(objc.selector(th.action_, signature=b"v@:@"))
        row.addSubview_(toggle)

        self._content_area.addSubview_(row)
        return row_y - 4

    def _model_selector(self, y, W):
        current_repo = (self._config.model_repo if self._config else "")
        models = list(AVAILABLE_MODELS.items())
        row_h  = 52 + len(models) * 30
        row_y  = y - row_h - 4
        row    = self._box(NSMakeRect(24, row_y, W - 48, row_h))

        row.addSubview_(self._lbl(NSMakeRect(14, row_h - 28, 140, 18), "Modèle MLX", _regular(13), _TEXT))
        row.addSubview_(self._lbl(NSMakeRect(14, row_h - 46, W - 80, 13),
                                  "Redémarrage requis après changement", _mono(10), _TEXT_DIM))

        for i, (name, (repo, ram, desc)) in enumerate(models):
            by         = row_h - 74 - i * 30
            is_current = (repo == current_repo)

            # Dot indicator
            dot = NSView.alloc().initWithFrame_(NSMakeRect(14, by + 7, 5, 5))
            dot.setWantsLayer_(True)
            dot.layer().setBackgroundColor_((_ACCENT if is_current else _SURFACE_2).CGColor())
            dot.layer().setCornerRadius_(2.5)
            row.addSubview_(dot)

            row.addSubview_(self._lbl(NSMakeRect(26,  by, 130, 20), name,
                            _bold(12) if is_current else _regular(12),
                            _TEXT if is_current else _TEXT_MUTED))
            row.addSubview_(self._lbl(NSMakeRect(162, by,  68, 20), ram,  _mono(10), _TEXT_DIM))
            row.addSubview_(self._lbl(NSMakeRect(236, by, 180, 20), desc, _regular(11), _TEXT_DIM))

            if not is_current:
                row.addSubview_(self._ghost_btn(
                    "Choisir", NSMakeRect(W - 48 - 72, by, 62, 22),
                    lambda s, r=repo: self._on_model_change(r), font_size=10
                ))

        self._content_area.addSubview_(row)
        return row_y - 4

    # ── Settings callbacks ────────────────────────────────────────────

    def _on_lang_change(self, lang, primary=True):
        if not self._config:
            return
        if primary:
            self._config.language = lang
        else:
            self._config.secondary_language = lang
        save_config(self._config)
        self._build_settings_tab()

    def _on_model_change(self, repo):
        if self._config:
            self._config.model_repo = repo
            save_config(self._config)
            self._build_settings_tab()

    def _on_toggle_sound(self, state):
        if self._config:
            self._config.sound_effects = state
            save_config(self._config)

    def _on_toggle_login(self, state):
        if self._config:
            self._config.launch_at_login = state
            save_config(self._config)

    def _on_delete_all(self, sender):
        self._history.clear()
        self._build_settings_tab()

    def _open_audio_file(self, sender):
        """Open NSOpenPanel and trigger file transcription."""
        if not self._on_import_audio:
            return
        panel = NSOpenPanel.openPanel()
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setTitle_("Importer un fichier audio")
        panel.setPrompt_("Transcrire")
        panel.setAllowedFileTypes_(["wav", "mp3", "m4a", "aiff", "aif", "flac", "ogg", "opus", "mp4", "mov"])
        if panel.runModal() == 1:  # NSModalResponseOK
            path = str(panel.URL().path())
            self._on_import_audio(path)

    # ══════════════════════════════════════════════
    # UI primitives
    # ══════════════════════════════════════════════

    def _lbl(self, frame, text, font, color):
        """Non-interactive label."""
        tf = NSTextField.alloc().initWithFrame_(frame)
        tf.setStringValue_(text)
        tf.setBezeled_(False)
        tf.setDrawsBackground_(False)
        tf.setEditable_(False)
        tf.setSelectable_(False)
        tf.setTextColor_(color)
        tf.setFont_(font)
        return tf

    def _box(self, frame, border=False):
        """Surface container — #111111 bg, optional 0.5px border."""
        v = NSView.alloc().initWithFrame_(frame)
        v.setWantsLayer_(True)
        v.layer().setCornerRadius_(6)
        v.layer().setBackgroundColor_(_SURFACE.CGColor())
        if border:
            v.layer().setBorderWidth_(0.5)
            v.layer().setBorderColor_(_BORDER.CGColor())
        return v

    def _ghost_btn(self, title, frame, callback, danger=False, font_size=11):
        """Outlined button — neutral or red (danger=True)."""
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

    def _scrollview(self, frame):
        sv = NSScrollView.alloc().initWithFrame_(frame)
        sv.setHasVerticalScroller_(True)
        sv.setAutohidesScrollers_(True)
        sv.setDrawsBackground_(False)
        sv.setBorderType_(0)
        return sv
