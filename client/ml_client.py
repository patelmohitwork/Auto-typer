import os
import sys
import time
import json
import random
import string
import uuid
import sqlite3
import threading
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from pynput.keyboard import Controller, Key, Listener

try:
    import pygetwindow as gw
except ImportError:
    gw = None

try:
    import winsound
except ImportError:
    winsound = None


# ---------------------------------------------------------------------------
# Monkeytype Light / White Color Palette Constants
# ---------------------------------------------------------------------------
MT_BG = "#F6F7F9"          # Soft off-white main background
MT_BG_ALT = "#FFFFFF"      # Pure white card / panel background
MT_BG_INPUT = "#EEF1F5"    # Subtle light-gray input box background
MT_MAIN = "#E2B714"        # Monkeytype signature yellow/gold accent (fills)
MT_MAIN_HOVER = "#C9A10E"  # Deeper gold for hover
MT_ACCENT = "#9A6700"      # High-contrast warm amber for accent text on white
MT_TEXT = "#18181B"        # Crisp near-black text
MT_SUB = "#64748B"         # Muted slate gray for secondary labels
MT_ERROR = "#DC2626"       # Crisp red for typing errors
MT_ERROR_BG = "#FEE2E2"    # Soft light-red error highlight
MT_BORDER = "#D1D5DB"      # Subtle separator border


# ---------------------------------------------------------------------------
# Database Management with Safe Schema Migrations
# ---------------------------------------------------------------------------

class LocalDatabaseManager:
    """Persistent storage manager for offline scripts with automated migration."""
    def __init__(self, db_path=None):
        if db_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.db_path = os.path.join(base_dir, "local_autotyper.db")
        else:
            self.db_path = db_path
        self.init_db()

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    def init_db(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS local_scripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                payload TEXT NOT NULL,
                wpm INTEGER DEFAULT 60,
                start_delay INTEGER DEFAULT 5,
                error_rate REAL DEFAULT 0.0,
                vnc_throttling INTEGER DEFAULT 0,
                shortcut_key TEXT DEFAULT 'F1',
                typing_mode TEXT DEFAULT 'HUMAN',
                repeat_count INTEGER DEFAULT 1,
                repeat_interval REAL DEFAULT 1.0,
                target_window TEXT DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()

        # Handle automatic schema migrations
        existing_cols = [row[1] for row in cursor.execute("PRAGMA table_info(local_scripts)").fetchall()]
        needed_columns = {
            'shortcut_key': "TEXT DEFAULT 'F1'",
            'typing_mode': "TEXT DEFAULT 'HUMAN'",
            'repeat_count': "INTEGER DEFAULT 1",
            'repeat_interval': "REAL DEFAULT 1.0",
            'target_window': "TEXT DEFAULT ''",
            'vnc_throttling': "INTEGER DEFAULT 0",
            'error_rate': "REAL DEFAULT 0.0",
            'start_delay': "INTEGER DEFAULT 5",
            'wpm': "INTEGER DEFAULT 60"
        }
        for col_name, col_type in needed_columns.items():
            if col_name not in existing_cols:
                try:
                    cursor.execute(f"ALTER TABLE local_scripts ADD COLUMN {col_name} {col_type}")
                except Exception as e:
                    print(f"Migration note for {col_name}: {e}")

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        conn.commit()
        conn.close()

    def get_setting(self, key, default=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM app_settings WHERE key = ?', (key,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else default

    def set_setting(self, key, value):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO app_settings (key, value) VALUES (?, ?) '
            'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
            (key, value)
        )
        conn.commit()
        conn.close()

    def save_script(self, title, payload, wpm=60, start_delay=5, error_rate=0.0,
                    vnc=0, shortcut_key='F1', typing_mode='HUMAN',
                    repeat_count=1, repeat_interval=1.0, target_window=''):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO local_scripts (
                title, payload, wpm, start_delay, error_rate, vnc_throttling,
                shortcut_key, typing_mode, repeat_count, repeat_interval, target_window
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (title, payload, int(wpm), int(start_delay), float(error_rate),
              int(vnc), shortcut_key, typing_mode, int(repeat_count), float(repeat_interval), target_window))
        new_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return new_id

    def update_script(self, script_id, title, payload, wpm=60, start_delay=5, error_rate=0.0,
                      vnc=0, shortcut_key='F1', typing_mode='HUMAN',
                      repeat_count=1, repeat_interval=1.0, target_window=''):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE local_scripts SET
                title = ?, payload = ?, wpm = ?, start_delay = ?, error_rate = ?,
                vnc_throttling = ?, shortcut_key = ?, typing_mode = ?,
                repeat_count = ?, repeat_interval = ?, target_window = ?
            WHERE id = ?
        ''', (title, payload, int(wpm), int(start_delay), float(error_rate),
              int(vnc), shortcut_key, typing_mode, int(repeat_count), float(repeat_interval), target_window, script_id))
        conn.commit()
        conn.close()

    def delete_script(self, script_id):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM local_scripts WHERE id = ?', (script_id,))
        conn.commit()
        conn.close()

    def fetch_all_scripts(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, title, payload, wpm, start_delay, error_rate,
                   vnc_throttling, shortcut_key, typing_mode, repeat_count,
                   repeat_interval, target_window, created_at
            FROM local_scripts ORDER BY id DESC
        ''')
        rows = cursor.fetchall()
        conn.close()
        return rows

    def export_all_to_json(self):
        rows = self.fetch_all_scripts()
        keys = ["id", "title", "payload", "wpm", "start_delay", "error_rate",
                "vnc_throttling", "shortcut_key", "typing_mode", "repeat_count",
                "repeat_interval", "target_window", "created_at"]
        data = [dict(zip(keys, row)) for row in rows]
        return json.dumps(data, indent=2)

    def import_from_json(self, json_data):
        if isinstance(json_data, str):
            records = json.loads(json_data)
        else:
            records = json_data
        count = 0
        for item in records:
            title = item.get("title", "Imported Script")
            payload = item.get("payload", "")
            if not payload:
                continue
            self.save_script(
                title=title,
                payload=payload,
                wpm=item.get("wpm", 60),
                start_delay=item.get("start_delay", 5),
                error_rate=item.get("error_rate", 0.0),
                vnc=item.get("vnc_throttling", 0),
                shortcut_key=item.get("shortcut_key", "F1"),
                typing_mode=item.get("typing_mode", "HUMAN"),
                repeat_count=item.get("repeat_count", 1),
                repeat_interval=item.get("repeat_interval", 1.0),
                target_window=item.get("target_window", "")
            )
            count += 1
        return count


# ---------------------------------------------------------------------------
# QWERTY Key Map for Typo Simulation
# ---------------------------------------------------------------------------

QWERTY_NEIGHBORS = {
    'q': ['w', 'a'], 'w': ['q', 'e', 'a', 's'], 'e': ['w', 'r', 's', 'd'],
    'r': ['e', 't', 'd', 'f', 'g'], 't': ['r', 'y', 'f', 'g'], 'y': ['t', 'u', 'g', 'h'],
    'u': ['y', 'i', 'h', 'j'], 'i': ['u', 'o', 'j', 'k'], 'o': ['i', 'p', 'k', 'l'],
    'p': ['o', 'l'], 'a': ['q', 'w', 's', 'z'], 's': ['a', 'w', 'e', 'd', 'x', 'z'],
    'd': ['s', 'e', 'r', 'f', 'c', 'x'], 'f': ['d', 'r', 't', 'g', 'v', 'c'],
    'g': ['f', 't', 'y', 'h', 'b', 'v'], 'h': ['g', 'y', 'u', 'j', 'n', 'b'],
    'j': ['h', 'u', 'i', 'k', 'm', 'n'], 'k': ['j', 'i', 'o', 'l', 'm'],
    'l': ['k', 'o', 'p'], 'z': ['a', 's', 'x'], 'x': ['z', 's', 'd', 'c'],
    'c': ['x', 'd', 'f', 'v'], 'v': ['c', 'f', 'g', 'b'], 'b': ['v', 'g', 'h', 'n'],
    'n': ['b', 'h', 'j', 'm'], 'm': ['n', 'j', 'k']
}

FUNCTION_KEY_NAMES = {f"F{i}": f"f{i}" for i in range(1, 13)}
MODIFIER_KEY_NAMES = {"CTRL": "ctrl", "CONTROL": "ctrl", "ALT": "alt", "SHIFT": "shift"}


def _build_modifier_aliases():
    aliases = {}
    for generic, variants in (
        (Key.ctrl, ('ctrl_l', 'ctrl_r')),
        (Key.alt, ('alt_l', 'alt_r', 'alt_gr')),
        (Key.shift, ('shift_l', 'shift_r')),
        (Key.cmd, ('cmd_l', 'cmd_r')),
    ):
        for variant_name in variants:
            variant_key = getattr(Key, variant_name, None)
            if variant_key is not None:
                aliases[variant_key] = generic
    return aliases


MODIFIER_ALIASES = _build_modifier_aliases()


def normalize_key(key):
    return MODIFIER_ALIASES.get(key, key)


# ---------------------------------------------------------------------------
# Window Focus Detection Helper
# ---------------------------------------------------------------------------

def get_active_window_title():
    if gw:
        try:
            win = gw.getActiveWindow()
            if win and win.title:
                return win.title.strip()
        except Exception:
            pass
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if hwnd:
            buf = ctypes.create_unicode_buffer(512)
            ctypes.windll.user32.GetWindowTextW(hwnd, buf, 512)
            return buf.value.strip()
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Macro Parsing & Dynamic Variable Expansion Engine
# ---------------------------------------------------------------------------

class MacroEngine:
    SPECIAL_KEYS = {
        '{ENTER}': Key.enter,
        '{TAB}': Key.tab,
        '{ESC}': Key.esc,
        '{ESCAPE}': Key.esc,
        '{BACKSPACE}': Key.backspace,
        '{DELETE}': Key.delete,
        '{UP}': Key.up,
        '{DOWN}': Key.down,
        '{LEFT}': Key.left,
        '{RIGHT}': Key.right,
        '{SPACE}': Key.space,
        '{HOME}': Key.home,
        '{END}': Key.end,
        '{PAGEUP}': Key.page_up,
        '{PAGEDOWN}': Key.page_down
    }

    @staticmethod
    def expand_dynamic_variables(text, clipboard_getter=None):
        now = datetime.now()
        text = text.replace('{DATE}', now.strftime('%Y-%m-%d'))
        text = text.replace('{TIME}', now.strftime('%H:%M:%S'))
        text = text.replace('{DATETIME}', now.strftime('%Y-%m-%d %H:%M:%S'))
        text = text.replace('{UUID}', str(uuid.uuid4())[:8])

        if '{CLIPBOARD}' in text and clipboard_getter:
            try:
                clip = clipboard_getter() or ""
                text = text.replace('{CLIPBOARD}', clip)
            except Exception:
                text = text.replace('{CLIPBOARD}', '')

        import re
        def replace_random(match):
            try:
                min_val = int(match.group(1)) if match.group(1) else 1
                max_val = int(match.group(2)) if match.group(2) else 100
                return str(random.randint(min_val, max_val))
            except Exception:
                return str(random.randint(1, 100))

        text = re.sub(r'\{RANDOM_NUM(?::(\d+):(\d+))?\}', replace_random, text)
        return text

    @classmethod
    def tokenize(cls, text):
        import re
        tokens = []
        pattern = re.compile(r'(\{DELAY:\d+\}|\{[A-Z]+\})', re.IGNORECASE)
        segments = pattern.split(text)

        for segment in segments:
            if not segment:
                continue
            seg_upper = segment.upper()
            if seg_upper.startswith('{DELAY:') and seg_upper.endswith('}'):
                try:
                    ms_val = int(seg_upper[7:-1])
                    tokens.append({'type': 'DELAY', 'ms': max(0, ms_val)})
                except ValueError:
                    for ch in segment:
                        tokens.append({'type': 'CHAR', 'char': ch})
            elif seg_upper in cls.SPECIAL_KEYS:
                tokens.append({'type': 'SPECIAL_KEY', 'key': cls.SPECIAL_KEYS[seg_upper], 'name': seg_upper})
            else:
                for ch in segment:
                    tokens.append({'type': 'CHAR', 'char': ch})

        return tokens


# ---------------------------------------------------------------------------
# Typing Simulation Engine (with AI Keystroke Dynamics Integration)
# ---------------------------------------------------------------------------

class TypistEngine:
    def __init__(self, ai_profile_path=None):
        self.ai_profile = None
        self.ai_profile_path = None
        self.last_error = None

        if ai_profile_path and ai_profile_path.strip():
            if not self.load_ai_profile(ai_profile_path):
                self.ai_profile_path = ai_profile_path.strip().strip('"').strip("'")
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            cand1 = os.path.join(base_dir, "typing_profile.json")
            cand2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "typing_profile.json")
            if os.path.exists(cand1):
                self.load_ai_profile(cand1)
            elif os.path.exists(cand2):
                self.load_ai_profile(cand2)

    def load_ai_profile(self, path):
        raw = (path or "").strip().strip('"').strip("'")
        if not raw:
            self.ai_profile = None
            self.ai_profile_path = None
            self.last_error = "No model path provided."
            return False

        resolved = os.path.expanduser(raw)
        if os.path.isdir(resolved):
            resolved = os.path.join(resolved, "typing_profile.json")

        if not os.path.isfile(resolved):
            self.ai_profile = None
            self.last_error = f"File not found: {resolved}"
            return False

        try:
            with open(resolved, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict) or ('transitions' not in data and 'global_stats' not in data):
                self.ai_profile = None
                self.last_error = "Invalid AI profile JSON (missing transitions/global_stats)."
                return False
            self.ai_profile = data
            self.ai_profile_path = os.path.abspath(resolved)
            self.last_error = None
            return True
        except Exception as e:
            print(f"Error loading AI typing profile: {e}")
            self.ai_profile = None
            self.last_error = f"Could not parse JSON: {e}"
            return False

    def get_profile_summary(self):
        if not self.ai_profile:
            return None
        transitions = self.ai_profile.get('transitions', {})
        stats = self.ai_profile.get('global_stats', {})
        base_wpm = stats.get('base_wpm', 75)
        return f"{len(transitions)} bigrams · {int(round(base_wpm))} base WPM"

    @staticmethod
    def get_neighbor_key(char):
        lower_char = char.lower()
        if lower_char in QWERTY_NEIGHBORS:
            neighbor = random.choice(QWERTY_NEIGHBORS[lower_char])
            return neighbor.upper() if char.isupper() else neighbor
        return char

    def calculate_char_delay(self, prev_char, char, wpm=60, error_rate=0.0, vnc=False, mode='HUMAN'):
        if mode == 'TURBO':
            return 0.001 if not vnc else 0.025

        base_delay = 60.0 / (max(1, wpm) * 5.0)

        if mode == 'CONSTANT':
            return max(0.025, base_delay) if vnc else base_delay

        if mode == 'AI_MODEL' and self.ai_profile:
            transitions = self.ai_profile.get('transitions', {})
            stats = self.ai_profile.get('global_stats', {})
            key = f"{prev_char}->{char}"

            if key in transitions:
                mean_f = transitions[key].get('flight_ms', 150.0)
            else:
                mean_f = stats.get('mean_flight_ms', 150.0)

            trained_wpm = stats.get('base_wpm', 75.0)
            ratio = (trained_wpm / max(20, wpm)) if wpm > 0 else 1.0
            delay_sec = (mean_f / 1000.0) * ratio
            std_sec = 0.015 * ratio
            sampled_delay = max(0.018, random.gauss(delay_sec, std_sec))
            return max(0.025, sampled_delay) if vnc else sampled_delay

        # HUMAN Mode
        delay = base_delay * random.uniform(0.80, 1.20)
        if char in ['.', '!', '?']:
            delay += random.uniform(0.20, 0.45)
        elif char in [',', ';', ':', '\n']:
            delay += random.uniform(0.10, 0.25)

        if vnc:
            delay = max(0.025, delay)

        return delay


# ---------------------------------------------------------------------------
# Monkeytype Interactive Typing Test & Telemetry Collector Studio
# ---------------------------------------------------------------------------

class MonkeytypeCollectorModal(tk.Toplevel):
    """
    Authentic Monkeytype-style Interactive Typing Test.
    Provides character-by-character live coloring, WPM & Accuracy HUD,
    and gathers precise keystroke telemetry for training the neural model.
    """
    WORD_BANKS = [
        "the", "be", "of", "and", "a", "to", "in", "he", "have", "it", "that", "for", "they", "with",
        "as", "not", "on", "she", "at", "by", "this", "we", "you", "do", "but", "his", "from", "they",
        "say", "her", "or", "an", "will", "my", "one", "all", "would", "there", "their", "what",
        "so", "up", "out", "if", "about", "who", "get", "which", "go", "me", "when", "make", "can",
        "like", "time", "no", "just", "him", "know", "take", "people", "into", "year", "your", "good",
        "some", "could", "them", "see", "other", "than", "then", "now", "look", "only", "come", "its",
        "over", "think", "also", "back", "after", "use", "two", "how", "our", "work", "first", "well",
        "way", "even", "new", "want", "because", "any", "these", "give", "day", "most", "us", "system",
        "python", "model", "network", "typing", "keystroke", "delay", "latency", "program", "speed", "test"
    ]

    def __init__(self, parent):
        super().__init__(parent)
        self.title("🐒 Monkeytype Telemetry Collector — AutoTyper")
        self.geometry("900x640")
        self.minsize(800, 560)
        self.configure(bg=MT_BG)
        self.transient(parent)
        self.grab_set()

        # Telemetry State
        self.records = []
        self.session_id = str(uuid.uuid4())[:8]
        self.last_press_time = None
        self.last_char = '^'
        self.key_press_times = {}

        # Monkeytype Test State
        self.word_count_target = 25
        self.target_text = ""
        self.char_index = 0
        self.test_started = False
        self.test_finished = False
        self.start_time = None
        self.correct_chars = 0
        self.incorrect_chars = 0

        self._build_ui()
        self.reset_test()

    def _build_ui(self):
        container = tk.Frame(self, bg=MT_BG, padx=25, pady=20)
        container.pack(fill="both", expand=True)

        # 1. Top Monkeytype Navigation Bar (Word Count Switcher)
        top_bar = tk.Frame(container, bg=MT_BG)
        top_bar.pack(fill="x", pady=(0, 15))

        lbl_logo = tk.Label(top_bar, text="🐒 monkeytype", font=("Segoe UI", 16, "bold"), bg=MT_BG, fg=MT_ACCENT)
        lbl_logo.pack(side="left")

        # Mode Pills Container
        pills_f = tk.Frame(top_bar, bg=MT_BG_ALT, padx=8, pady=4, highlightbackground=MT_BORDER, highlightthickness=1)
        pills_f.pack(side="right")

        tk.Label(pills_f, text="words:", font=("Segoe UI", 9, "bold"), bg=MT_BG_ALT, fg=MT_SUB).pack(side="left", padx=(4, 8))

        self.pill_buttons = {}
        for count in (10, 25, 50, 100):
            btn = tk.Button(pills_f, text=str(count), font=("Segoe UI", 9, "bold"),
                            bg=MT_BG_ALT, fg=MT_ACCENT if count == self.word_count_target else MT_SUB,
                            activebackground=MT_BG_ALT, activeforeground=MT_ACCENT,
                            relief="flat", borderwidth=0, cursor="hand2",
                            command=lambda c=count: self.set_word_count(c))
            btn.pack(side="left", padx=5)
            self.pill_buttons[count] = btn

        # 2. Live Monkeytype HUD (Big WPM & ACC)
        hud_bar = tk.Frame(container, bg=MT_BG)
        hud_bar.pack(fill="x", pady=(0, 15))

        self.lbl_hud_wpm = tk.Label(hud_bar, text="0", font=("Consolas", 34, "bold"), bg=MT_BG, fg=MT_ACCENT)
        self.lbl_hud_wpm.pack(side="left")

        lbl_wpm_desc = tk.Label(hud_bar, text="wpm", font=("Segoe UI", 12), bg=MT_BG, fg=MT_SUB)
        lbl_wpm_desc.pack(side="left", padx=(4, 25), pady=(12, 0))

        self.lbl_hud_acc = tk.Label(hud_bar, text="100%", font=("Consolas", 34, "bold"), bg=MT_BG, fg=MT_TEXT)
        self.lbl_hud_acc.pack(side="left")

        lbl_acc_desc = tk.Label(hud_bar, text="acc", font=("Segoe UI", 12), bg=MT_BG, fg=MT_SUB)
        lbl_acc_desc.pack(side="left", padx=(4, 0), pady=(12, 0))

        self.lbl_status_badge = tk.Label(hud_bar, text="press any key to start typing", font=("Segoe UI", 10), bg=MT_BG, fg=MT_SUB)
        self.lbl_status_badge.pack(side="right", pady=(12, 0))

        # 3. Authentic Monkeytype Text Display Area
        text_f = tk.Frame(container, bg=MT_BG, padx=4, pady=4)
        text_f.pack(fill="both", expand=True)

        self.txt_display = tk.Text(text_f, wrap="word", font=("Consolas", 18), bg=MT_BG, fg=MT_SUB,
                                   relief="flat", borderwidth=0, cursor="xterm", selectbackground=MT_BG,
                                   highlightthickness=0, height=5)
        self.txt_display.pack(fill="both", expand=True)

        # Configure Character Tags
        self.txt_display.tag_config("untyped", foreground=MT_SUB)
        self.txt_display.tag_config("correct", foreground=MT_TEXT)
        self.txt_display.tag_config("incorrect", foreground=MT_ERROR, background=MT_ERROR_BG)
        self.txt_display.tag_config("cursor", background=MT_MAIN, foreground=MT_TEXT)
        self.txt_display.config(state="disabled")

        # 4. Telemetry Counter Footer Bar
        stats_f = tk.Frame(container, bg=MT_BG_ALT, padx=12, pady=10, highlightbackground=MT_BORDER, highlightthickness=1)
        stats_f.pack(fill="x", pady=(15, 0))

        self.lbl_telemetry_info = tk.Label(stats_f, text="Keystrokes Gathered: 0 | Latency Data: Ready for Colab",
                                           font=("Segoe UI", 9, "bold"), bg=MT_BG_ALT, fg=MT_TEXT)
        self.lbl_telemetry_info.pack(side="left")

        btn_restart = tk.Button(stats_f, text="🔄 Restart (Tab+Enter)", font=("Segoe UI", 9, "bold"),
                                bg=MT_BG_INPUT, fg=MT_ACCENT, activebackground=MT_BORDER, activeforeground=MT_ACCENT,
                                relief="flat", padx=10, pady=4, cursor="hand2", command=self.reset_test)
        btn_restart.pack(side="right", padx=(8, 0))

        btn_seed = tk.Button(stats_f, text="✨ Synthesize 2500+", font=("Segoe UI", 9, "bold"),
                             bg=MT_BG_INPUT, fg=MT_SUB, activebackground=MT_BORDER, activeforeground=MT_TEXT,
                             relief="flat", padx=10, pady=4, cursor="hand2", command=self.synthesize_seed_dataset)
        btn_seed.pack(side="right", padx=(8, 0))

        btn_export = tk.Button(stats_f, text="💾 Export CSV for Colab", font=("Segoe UI", 9, "bold"),
                               bg=MT_MAIN, fg=MT_TEXT, activebackground=MT_MAIN_HOVER, activeforeground=MT_TEXT,
                               relief="flat", padx=14, pady=4, cursor="hand2", command=self.export_csv)
        btn_export.pack(side="right")

        # Global Keystroke Bindings
        self.bind("<KeyPress>", self._on_key_press)
        self.bind("<KeyRelease>", self._on_key_release)
        self.bind("<Tab>", lambda e: "break")

    def set_word_count(self, count):
        self.word_count_target = count
        for c, btn in self.pill_buttons.items():
            btn.config(fg=MT_ACCENT if c == count else MT_SUB)
        self.reset_test()

    def reset_test(self):
        # Sample random words
        words = [random.choice(self.WORD_BANKS) for _ in range(self.word_count_target)]
        self.target_text = " ".join(words)
        self.char_index = 0
        self.test_started = False
        self.test_finished = False
        self.start_time = None
        self.correct_chars = 0
        self.incorrect_chars = 0
        self.last_press_time = None
        self.last_char = '^'
        self.key_press_times.clear()

        self.lbl_hud_wpm.config(text="0")
        self.lbl_hud_acc.config(text="100%")
        self.lbl_status_badge.config(text="press any key to start typing", fg=MT_SUB)

        self._render_text()

    def _render_text(self):
        self.txt_display.config(state="normal")
        self.txt_display.delete("1.0", tk.END)
        self.txt_display.insert(tk.END, self.target_text, "untyped")

        # Highlight Cursor
        if self.char_index < len(self.target_text):
            cur_idx_start = f"1.0 + {self.char_index} chars"
            cur_idx_end = f"1.0 + {self.char_index + 1} chars"
            self.txt_display.tag_remove("untyped", cur_idx_start, cur_idx_end)
            self.txt_display.tag_add("cursor", cur_idx_start, cur_idx_end)

        self.txt_display.config(state="disabled")

    def _on_key_press(self, event):
        if event.keysym in ('Tab', 'Escape', 'Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R'):
            if event.keysym == 'Tab':
                self.reset_test()
            return

        if self.test_finished:
            return

        now = time.perf_counter()
        if not self.test_started:
            self.test_started = True
            self.start_time = now
            self.lbl_status_badge.config(text="typing in progress...", fg=MT_ACCENT)

        key_sym = event.keysym
        char = event.char
        self.key_press_times[key_sym] = now

        # Compute Flight Time
        flight_ms = 0.0
        if self.last_press_time is not None:
            flight_ms = (now - self.last_press_time) * 1000.0
        self.last_press_time = now

        if key_sym == "BackSpace":
            if self.char_index > 0:
                self.char_index -= 1
                self._update_char_display(self.char_index, "untyped")
                # Move cursor
                self._render_text_cursor_only()
            return

        if not char or self.char_index >= len(self.target_text):
            return

        target_ch = self.target_text[self.char_index]
        is_correct = (char == target_ch)

        if is_correct:
            self.correct_chars += 1
            tag = "correct"
        else:
            self.incorrect_chars += 1
            tag = "incorrect"

        # Record Keystroke Dynamics Telemetry
        key_type = 'letter' if char.isalpha() else ('space' if char == ' ' else 'punct')
        record = {
            'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
            'session_id': self.session_id,
            'prev_char': self.last_char,
            'curr_char': char,
            'dwell_time_ms': 75.0,
            'flight_time_ms': round(max(10.0, flight_ms), 2) if flight_ms > 0 else 120.0,
            'key_type': key_type,
            'is_error': 0 if is_correct else 1,
            'wpm': self._calc_wpm(now)
        }
        self.records.append(record)
        self.last_char = char

        # Update display of current char
        self._update_char_display(self.char_index, tag)
        self.char_index += 1

        # Check for completion
        if self.char_index >= len(self.target_text):
            self._finish_test(now)
        else:
            self._render_text_cursor_only()

        # Update HUD
        self._update_hud(now)

    def _on_key_release(self, event):
        now = time.perf_counter()
        key_sym = event.keysym
        if key_sym in self.key_press_times and self.records:
            down_time = self.key_press_times.pop(key_sym)
            dwell_ms = (now - down_time) * 1000.0
            self.records[-1]['dwell_time_ms'] = round(max(10.0, dwell_ms), 2)

    def _update_char_display(self, index, tag):
        self.txt_display.config(state="normal")
        start = f"1.0 + {index} chars"
        end = f"1.0 + {index + 1} chars"
        for t in ("untyped", "correct", "incorrect", "cursor"):
            self.txt_display.tag_remove(t, start, end)
        self.txt_display.tag_add(tag, start, end)
        self.txt_display.config(state="disabled")

    def _render_text_cursor_only(self):
        self.txt_display.config(state="normal")
        # Remove old cursor tag across whole text
        self.txt_display.tag_remove("cursor", "1.0", tk.END)
        if self.char_index < len(self.target_text):
            start = f"1.0 + {self.char_index} chars"
            end = f"1.0 + {self.char_index + 1} chars"
            self.txt_display.tag_remove("untyped", start, end)
            self.txt_display.tag_add("cursor", start, end)
        self.txt_display.config(state="disabled")

    def _calc_wpm(self, now):
        if not self.start_time or self.char_index == 0:
            return 0
        elapsed_min = (now - self.start_time) / 60.0
        if elapsed_min <= 0:
            return 0
        words = (self.char_index / 5.0)
        return int(words / elapsed_min)

    def _update_hud(self, now):
        wpm = self._calc_wpm(now)
        total_typed = self.correct_chars + self.incorrect_chars
        acc = int((self.correct_chars / max(1, total_typed)) * 100)

        self.lbl_hud_wpm.config(text=str(wpm))
        self.lbl_hud_acc.config(text=f"{acc}%")
        self.lbl_telemetry_info.config(text=f"Keystrokes Gathered: {len(self.records)} | Session: {self.session_id}")

    def _finish_test(self, now):
        self.test_finished = True
        final_wpm = self._calc_wpm(now)
        total_typed = self.correct_chars + self.incorrect_chars
        final_acc = int((self.correct_chars / max(1, total_typed)) * 100)

        self.lbl_status_badge.config(text=f"✨ test completed! final speed: {final_wpm} wpm | acc: {final_acc}%", fg=MT_ACCENT)
        self.lbl_telemetry_info.config(text=f"✅ Session Complete! Total Samples: {len(self.records)} | Ready to Export CSV")

    def synthesize_seed_dataset(self):
        seed_text = (
            "The quick brown fox jumps over the lazy dog. Writing modular code in Python is productive. "
            "Keystroke dynamics measure the dwell time and flight time between consecutive characters. "
            "Neural network models capture nonlinear motor habits and digraph latencies accurately."
        ) * 10

        prev = '^'
        base_delay = 60.0 / (75.0 * 5.0) * 1000.0
        fast_bigrams = {'th', 'he', 'in', 'er', 'an', 're', 'on', 'at', 'en', 'nd', 'ti', 'es', 'or'}

        count = 0
        for ch in seed_text:
            pair = (prev + ch).lower()
            if pair in fast_bigrams:
                flight = max(30.0, random.gauss(base_delay * 0.65, 20.0))
            elif ch in ['.', '!', '?', ';']:
                flight = max(100.0, random.gauss(base_delay + 250.0, 45.0))
            elif ch == ' ':
                flight = max(40.0, random.gauss(base_delay + 60.0, 30.0))
            else:
                flight = max(35.0, random.gauss(base_delay, 28.0))

            dwell = max(25.0, random.gauss(85.0, 15.0))
            is_err = 1 if (ch.isalpha() and random.random() < 0.02) else 0

            self.records.append({
                'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                'session_id': self.session_id,
                'prev_char': prev,
                'curr_char': ch,
                'dwell_time_ms': round(dwell, 2),
                'flight_time_ms': round(flight, 2),
                'key_type': 'letter' if ch.isalpha() else ('space' if ch == ' ' else 'punct'),
                'is_error': is_err,
                'wpm': round(75.0 + random.gauss(0, 3), 1)
            })
            prev = ch
            count += 1

        self.lbl_telemetry_info.config(text=f"✨ Synthesized {count} samples! Total in memory: {len(self.records)}")
        messagebox.showinfo("Synthesized", f"Successfully synthesized {count} realistic keystroke samples!\nTotal records: {len(self.records)}")

    def export_csv(self):
        if not self.records:
            messagebox.showwarning("No Telemetry Data", "Please complete a typing test or click 'Synthesize' before exporting.")
            return

        path = filedialog.asksaveasfilename(
            title="Save Keystroke Dynamics Dataset (CSV)",
            initialfile="typing_dynamics_dataset.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")]
        )
        if path:
            try:
                import csv
                fieldnames = ["timestamp", "session_id", "prev_char", "curr_char", "dwell_time_ms", "flight_time_ms", "key_type", "is_error", "wpm"]
                with open(path, 'w', newline='', encoding='utf-8') as fh:
                    writer = csv.DictWriter(fh, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(self.records)

                messagebox.showinfo("Export Successful", f"Saved {len(self.records)} records to:\n{os.path.basename(path)}\n\nNow upload this file to Google Colab to train your AI typing model!")
            except Exception as e:
                messagebox.showerror("Export Error", str(e))


# ---------------------------------------------------------------------------
# Main Offline AutoTyper Application (Monkeytype Dark Theme)
# ---------------------------------------------------------------------------

class AutoTyperApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("🐒 AutoTyper & Macro Studio (Monkeytype Edition)")
        self.geometry("780x700")
        self.minsize(700, 630)
        self.configure(bg=MT_BG)

        # Database & Core Engines
        self.db = LocalDatabaseManager()
        self.macro_engine = MacroEngine()
        saved_model_path = self.db.get_setting('ai_profile_path')
        self.typist_engine = TypistEngine(ai_profile_path=saved_model_path)
        self.keyboard = Controller()

        # Threading & Execution State Flags
        self.is_typing = False
        self.is_paused = False
        self.stop_requested = threading.Event()
        self.pause_requested = threading.Event()
        self._simulating_key = False

        # Hotkeys & Scripts Lookup Map
        self.current_keys = set()
        self.script_shortcuts = {}
        self.script_data = {}
        self.current_loaded_script_id = None
        self.mode_buttons = {}

        # Configure Monkeytype Styles
        self._init_monkeytype_styles()

        # Build Monkeytype UI
        self._build_ui()
        self._refresh_model_status()
        self.on_mode_change()

        # Setup Global Hotkey Listener
        self._setup_hotkey_listener()

        # Populate Saved Scripts Dropdown
        self.refresh_script_list()
        self._update_automation_tab_badge()

    def _init_monkeytype_styles(self):
        self.style = ttk.Style(self)
        self.style.theme_use('clam')

        self.option_add('*TCombobox*Listbox.background', MT_BG_ALT)
        self.option_add('*TCombobox*Listbox.foreground', MT_TEXT)
        self.option_add('*TCombobox*Listbox.selectBackground', MT_MAIN)
        self.option_add('*TCombobox*Listbox.selectForeground', MT_TEXT)

        self.style.configure('.', background=MT_BG, foreground=MT_TEXT, font=('Segoe UI', 10))
        self.style.configure('TFrame', background=MT_BG)
        self.style.configure('Card.TFrame', background=MT_BG_ALT, relief='flat')

        # Clean Notebook Tabs inside Settings Card
        self.style.configure('TNotebook', background=MT_BG_ALT, borderwidth=1, tabmargins=[0, 0, 0, 0],
                             bordercolor=MT_BORDER, lightcolor=MT_BG_ALT, darkcolor=MT_BG_ALT)
        self.style.configure('TNotebook.Tab', background=MT_BG_INPUT, foreground=MT_SUB,
                             font=('Segoe UI', 9, 'bold'), padding=[14, 6], borderwidth=1,
                             bordercolor=MT_BORDER, lightcolor=MT_BG_INPUT, darkcolor=MT_BG_INPUT,
                             focuscolor=MT_BG_ALT)
        self.style.map('TNotebook.Tab',
                       background=[('selected', MT_BG_ALT), ('active', MT_BORDER)],
                       foreground=[('selected', MT_ACCENT), ('active', MT_TEXT)],
                       lightcolor=[('selected', MT_BG_ALT)],
                       darkcolor=[('selected', MT_BG_ALT)])

        self.style.configure('Vertical.TScrollbar', background=MT_BORDER, troughcolor=MT_BG_INPUT,
                             bordercolor=MT_BG_INPUT, lightcolor=MT_BORDER, darkcolor=MT_BORDER,
                             arrowcolor=MT_SUB)
        self.style.map('Vertical.TScrollbar', background=[('active', MT_SUB)])

        # Modern Monkeytype Buttons
        self.style.configure('Primary.TButton', background=MT_MAIN, foreground=MT_TEXT, font=('Segoe UI', 9, 'bold'), borderwidth=0, padding=[10, 5])
        self.style.map('Primary.TButton', background=[('active', MT_MAIN_HOVER), ('disabled', MT_BORDER)],
                       foreground=[('disabled', MT_SUB)])

        self.style.configure('Secondary.TButton', background=MT_BG_INPUT, foreground=MT_TEXT, font=('Segoe UI', 9), borderwidth=0, padding=[8, 4])
        self.style.map('Secondary.TButton', background=[('active', MT_BORDER)])

        self.style.configure('Warning.TButton', background="#D97706", foreground="#FFFFFF", font=('Segoe UI', 9, 'bold'), borderwidth=0, padding=[10, 5])
        self.style.map('Warning.TButton', background=[('active', '#B45309')])

        self.style.configure('Danger.TButton', background=MT_ERROR, foreground="#FFFFFF", font=('Segoe UI', 9, 'bold'), borderwidth=0, padding=[10, 5])
        self.style.map('Danger.TButton', background=[('active', '#B91C1C')])

        self.style.configure('Gold.Horizontal.TProgressbar', troughcolor=MT_BG_INPUT, background=MT_MAIN,
                             bordercolor=MT_BG_INPUT, lightcolor=MT_MAIN, darkcolor=MT_MAIN, thickness=6)

        self.style.configure('TScale', background=MT_BG_ALT, troughcolor=MT_BG_INPUT, bordercolor=MT_BORDER,
                             sliderthickness=14, lightcolor=MT_MAIN, darkcolor=MT_MAIN)

        self.style.configure('TCombobox', fieldbackground=MT_BG_INPUT, background=MT_BG_INPUT,
                             foreground=MT_TEXT, arrowcolor=MT_TEXT, bordercolor=MT_BORDER,
                             lightcolor=MT_BG_INPUT, darkcolor=MT_BG_INPUT)
        self.style.map('TCombobox',
                       fieldbackground=[('readonly', MT_BG_INPUT)],
                       foreground=[('readonly', MT_TEXT)],
                       selectbackground=[('readonly', MT_BG_INPUT)],
                       selectforeground=[('readonly', MT_TEXT)])

        self.style.configure('TSpinbox', fieldbackground=MT_BG_INPUT, background=MT_BG_INPUT,
                             foreground=MT_TEXT, arrowcolor=MT_TEXT, bordercolor=MT_BORDER)

        self.style.configure('TCheckbutton', background=MT_BG_ALT, foreground=MT_TEXT)
        self.style.map('TCheckbutton', background=[('active', MT_BG_ALT)], foreground=[('active', MT_ACCENT)])

        self.style.configure('Treeview', background=MT_BG_ALT, fieldbackground=MT_BG_ALT,
                             foreground=MT_TEXT, bordercolor=MT_BORDER, rowheight=24)
        self.style.map('Treeview', background=[('selected', MT_MAIN)], foreground=[('selected', MT_TEXT)])
        self.style.configure('Treeview.Heading', background=MT_BG_INPUT, foreground=MT_TEXT,
                             font=('Segoe UI', 9, 'bold'), relief='flat')

    def _make_card(self, parent, padx=12, pady=10):
        return tk.Frame(parent, bg=MT_BG_ALT, padx=padx, pady=pady,
                        highlightbackground=MT_BORDER, highlightthickness=1)

    def _build_ui(self):
        container = tk.Frame(self, bg=MT_BG, padx=16, pady=14)
        container.pack(expand=True, fill="both")

        # 1. Clean Header Bar
        header = tk.Frame(container, bg=MT_BG)
        header.pack(fill="x", pady=(0, 10))

        tk.Label(header, text="🐒 monkeytype auto-typer", font=("Segoe UI", 15, "bold"),
                 bg=MT_BG, fg=MT_ACCENT).pack(side="left")

        self.var_sound = tk.BooleanVar(value=True)
        chk_sound = tk.Checkbutton(header, text="♪ Sound", variable=self.var_sound, bg=MT_BG, fg=MT_TEXT,
                                   selectcolor=MT_BG_ALT, activebackground=MT_BG, activeforeground=MT_ACCENT,
                                   font=("Segoe UI", 9), cursor="hand2")
        chk_sound.pack(side="right", padx=(10, 0))

        btn_collector = tk.Button(header, text="Gather Typing Data", font=("Segoe UI", 9, "bold"),
                                  bg=MT_BG_ALT, fg=MT_ACCENT, activebackground=MT_BG_INPUT, activeforeground=MT_ACCENT,
                                  relief="flat", padx=10, pady=3, cursor="hand2",
                                  highlightbackground=MT_BORDER, highlightthickness=1,
                                  command=self.open_monkeytype_collector)
        btn_collector.pack(side="right")

        # 2. Compact Script Bar
        lib_card = self._make_card(container, padx=12, pady=8)
        lib_card.pack(fill="x", pady=(0, 10))

        tk.Label(lib_card, text="Script:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        self.cbo_scripts = ttk.Combobox(lib_card, state="readonly", width=28)
        self.cbo_scripts.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.cbo_scripts.bind("<<ComboboxSelected>>", self.on_script_selected)

        ttk.Button(lib_card, text="New", style="Secondary.TButton", command=self.reset_to_new_script).pack(side="left", padx=(0, 4))
        ttk.Button(lib_card, text="Save", style="Primary.TButton", command=self.save_current_script).pack(side="left", padx=(0, 4))
        ttk.Button(lib_card, text="Library...", style="Secondary.TButton", command=self.open_saved_text_window).pack(side="left")

        # 3. Payload Editor Card
        editor_card = self._make_card(container, padx=12, pady=10)
        editor_card.pack(fill="both", expand=True, pady=(0, 10))

        editor_top = tk.Frame(editor_card, bg=MT_BG_ALT)
        editor_top.pack(fill="x", pady=(0, 8))

        tk.Label(editor_top, text="PAYLOAD", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 8, "bold")).pack(side="left")
        self.lbl_counts = tk.Label(editor_top, text="0 chars · 0 words · 1 line", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 8))
        self.lbl_counts.pack(side="left", padx=(10, 0))

        ttk.Button(editor_top, text="Clear", style="Secondary.TButton", command=self.clear_payload).pack(side="right", padx=(4, 0))
        ttk.Button(editor_top, text="Paste", style="Secondary.TButton", command=self.paste_from_clipboard).pack(side="right", padx=(4, 0))
        ttk.Button(editor_top, text="Open File...", style="Secondary.TButton", command=self.load_payload_from_file).pack(side="right", padx=(4, 0))

        # Clean Macro Tag Dropdown Menu (replaces crowded row of tag buttons)
        macro_btn = tk.Menubutton(editor_top, text="+ Macro ▾", bg=MT_BG_INPUT, fg=MT_ACCENT,
                                  activebackground=MT_BORDER, activeforeground=MT_ACCENT,
                                  font=("Segoe UI", 9, "bold"), relief="flat", padx=8, pady=3, cursor="hand2")
        macro_menu = tk.Menu(macro_btn, tearoff=0, bg=MT_BG_ALT, fg=MT_TEXT,
                             activebackground=MT_MAIN, activeforeground=MT_TEXT, font=("Segoe UI", 9))
        macro_items = [
            ("{DELAY:500}   — Pause 500 ms", "{DELAY:500}"),
            ("{ENTER}       — Press Enter", "{ENTER}"),
            ("{TAB}         — Press Tab", "{TAB}"),
            ("{ESC}         — Press Escape", "{ESC}"),
            ("{BACKSPACE}   — Backspace", "{BACKSPACE}"),
            ("{DELETE}      — Delete", "{DELETE}"),
            None,
            ("{UP}          — Arrow Up", "{UP}"),
            ("{DOWN}        — Arrow Down", "{DOWN}"),
            ("{LEFT}        — Arrow Left", "{LEFT}"),
            ("{RIGHT}       — Arrow Right", "{RIGHT}"),
            None,
            ("{CLIPBOARD}   — Paste Clipboard", "{CLIPBOARD}"),
            ("{DATE}        — Date (YYYY-MM-DD)", "{DATE}"),
            ("{TIME}        — Time (HH:MM:SS)", "{TIME}"),
            ("{DATETIME}    — Full Timestamp", "{DATETIME}"),
            ("{RANDOM_NUM:1:100} — Random Int", "{RANDOM_NUM:1:100}"),
            ("{UUID}        — 8-char Random ID", "{UUID}"),
        ]
        for item in macro_items:
            if item is None:
                macro_menu.add_separator()
            else:
                label, tag_text = item
                macro_menu.add_command(label=label, command=lambda t=tag_text: self.insert_macro_tag(t))
        macro_btn.config(menu=macro_menu)
        macro_btn.pack(side="right", padx=(0, 6))

        txt_frame = tk.Frame(editor_card, bg=MT_BG_INPUT, padx=6, pady=6, highlightbackground=MT_BORDER, highlightthickness=1)
        txt_frame.pack(fill="both", expand=True)

        scroll = ttk.Scrollbar(txt_frame)
        scroll.pack(side="right", fill="y")

        self.txt_payload = tk.Text(txt_frame, wrap="word", font=("Consolas", 10), bg=MT_BG_INPUT, fg=MT_TEXT,
                                   insertbackground=MT_TEXT, relief="flat", borderwidth=0, yscrollcommand=scroll.set, height=7)
        self.txt_payload.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.txt_payload.yview)
        self.txt_payload.bind("<KeyRelease>", self.update_char_count)

        # 4. Tabbed Controls Card (Typing & AI | Automation & Window)
        controls_card = self._make_card(container, padx=12, pady=10)
        controls_card.pack(fill="x", pady=(0, 10))

        self.notebook = ttk.Notebook(controls_card)
        self.notebook.pack(fill="x")

        tab_typing = tk.Frame(self.notebook, bg=MT_BG_ALT, padx=10, pady=10)
        self.tab_auto = tk.Frame(self.notebook, bg=MT_BG_ALT, padx=10, pady=10)
        self.notebook.add(tab_typing, text="  Typing & AI  ")
        self.notebook.add(self.tab_auto, text="  Automation & Window  ")

        # --- Tab 1: Typing & AI ---
        row_modes = tk.Frame(tab_typing, bg=MT_BG_ALT)
        row_modes.pack(fill="x", pady=(0, 10))

        tk.Label(row_modes, text="Mode:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=10, anchor="w").pack(side="left")

        pill_track = tk.Frame(row_modes, bg=MT_BG_INPUT, padx=3, pady=3)
        pill_track.pack(side="left", fill="x", expand=True)

        self.var_mode = tk.StringVar(value="HUMAN")
        modes = [
            ("Natural Human", "HUMAN"),
            ("AI Model", "AI_MODEL"),
            ("Constant", "CONSTANT"),
            ("Turbo", "TURBO"),
            ("Instant Paste", "PASTE")
        ]
        for m_label, m_val in modes:
            btn = tk.Button(pill_track, text=m_label, font=("Segoe UI", 9, "bold"),
                            relief="flat", borderwidth=0, padx=10, pady=3, cursor="hand2",
                            command=lambda v=m_val: self._select_mode(v))
            btn.pack(side="left", fill="x", expand=True, padx=2)
            self.mode_buttons[m_val] = btn

        # Dedicated AI Model Location Row
        row_model = tk.Frame(tab_typing, bg=MT_BG_ALT)
        row_model.pack(fill="x", pady=(0, 2))

        tk.Label(row_model, text="Model Path:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=10, anchor="w").pack(side="left")

        self.var_model_path = tk.StringVar(value=self.typist_engine.ai_profile_path or "")
        self.ent_model_path = tk.Entry(row_model, textvariable=self.var_model_path,
                                       bg=MT_BG_INPUT, fg=MT_TEXT, insertbackground=MT_TEXT,
                                       relief="flat", font=("Consolas", 9),
                                       highlightbackground=MT_BORDER, highlightthickness=1)
        self.ent_model_path.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        self.ent_model_path.bind("<Return>", lambda _e: self.load_ai_profile_from_entry(switch_mode=True))

        ttk.Button(row_model, text="Browse...", style="Secondary.TButton", command=self.load_ai_profile_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(row_model, text="Load", style="Secondary.TButton", command=lambda: self.load_ai_profile_from_entry(switch_mode=True)).pack(side="left")

        row_model_status = tk.Frame(tab_typing, bg=MT_BG_ALT)
        row_model_status.pack(fill="x", pady=(2, 10))
        tk.Label(row_model_status, text="", bg=MT_BG_ALT, width=10).pack(side="left")
        self.lbl_model_status = tk.Label(row_model_status, text="", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 8), anchor="w")
        self.lbl_model_status.pack(side="left", fill="x", expand=True)

        # Clean 2-Row Sliders Grid
        f_sliders = tk.Frame(tab_typing, bg=MT_BG_ALT)
        f_sliders.pack(fill="x")

        tk.Label(f_sliders, text="Speed:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=10, anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.sld_wpm = ttk.Scale(f_sliders, from_=20, to=200, value=60, command=self.update_slider_labels)
        self.sld_wpm.grid(row=0, column=1, columnspan=4, sticky="ew", padx=(0, 8), pady=(0, 6))
        self.lbl_wpm_val = tk.Label(f_sliders, text="60 WPM", bg=MT_BG_ALT, fg=MT_ACCENT, width=10, anchor="e", font=("Segoe UI", 9, "bold"))
        self.lbl_wpm_val.grid(row=0, column=5, sticky="e", pady=(0, 6))

        tk.Label(f_sliders, text="Start Delay:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=10, anchor="w").grid(row=1, column=0, sticky="w")
        self.sld_delay = ttk.Scale(f_sliders, from_=0, to=15, value=5, command=self.update_slider_labels)
        self.sld_delay.grid(row=1, column=1, sticky="ew", padx=(0, 6))
        self.lbl_delay_val = tk.Label(f_sliders, text="5s", bg=MT_BG_ALT, fg=MT_ACCENT, width=5, anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl_delay_val.grid(row=1, column=2, padx=(0, 14))

        tk.Label(f_sliders, text="Typo Rate:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold")).grid(row=1, column=3, sticky="w", padx=(0, 6))
        self.sld_error = ttk.Scale(f_sliders, from_=0, to=5, value=0, command=self.update_slider_labels)
        self.sld_error.grid(row=1, column=4, sticky="ew", padx=(0, 8))
        self.lbl_error_val = tk.Label(f_sliders, text="0 / 10", bg=MT_BG_ALT, fg=MT_ACCENT, width=10, anchor="e", font=("Segoe UI", 9, "bold"))
        self.lbl_error_val.grid(row=1, column=5, sticky="e")

        f_sliders.columnconfigure(1, weight=1)
        f_sliders.columnconfigure(4, weight=1)

        # --- Tab 2: Automation & Window ---
        row_win = tk.Frame(self.tab_auto, bg=MT_BG_ALT)
        row_win.pack(fill="x", pady=(0, 10))

        tk.Label(row_win, text="Target Window:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=13, anchor="w").pack(side="left")
        self.ent_target_win = tk.Entry(row_win, bg=MT_BG_INPUT, fg=MT_TEXT, insertbackground=MT_TEXT,
                                       relief="flat", font=("Segoe UI", 9),
                                       highlightbackground=MT_BORDER, highlightthickness=1)
        self.ent_target_win.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        self.ent_target_win.bind("<KeyRelease>", lambda _e: self._update_automation_tab_badge())
        ttk.Button(row_win, text="Pick Window (3s)", style="Secondary.TButton", command=self.pick_target_window).pack(side="left", padx=(0, 4))
        ttk.Button(row_win, text="Clear", style="Secondary.TButton", command=self._clear_target_window).pack(side="left")

        row_loop = tk.Frame(self.tab_auto, bg=MT_BG_ALT)
        row_loop.pack(fill="x", pady=(0, 10))

        tk.Label(row_loop, text="Repeat Count:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold"), width=13, anchor="w").pack(side="left")
        self.spn_repeat = ttk.Spinbox(row_loop, from_=0, to=9999, width=6, command=self._update_automation_tab_badge)
        self.spn_repeat.set(1)
        self.spn_repeat.pack(side="left", padx=(0, 6))
        self.spn_repeat.bind("<KeyRelease>", lambda _e: self._update_automation_tab_badge())
        tk.Label(row_loop, text="(0 = infinite loop)", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 8)).pack(side="left", padx=(0, 24))

        tk.Label(row_loop, text="Script Hotkey:", bg=MT_BG_ALT, fg=MT_SUB, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        self.ent_shortcut = tk.Entry(row_loop, width=10, bg=MT_BG_INPUT, fg=MT_ACCENT, insertbackground=MT_TEXT,
                                     relief="flat", font=("Consolas", 9, "bold"),
                                     highlightbackground=MT_BORDER, highlightthickness=1)
        self.ent_shortcut.insert(0, "F1")
        self.ent_shortcut.pack(side="left", ipady=3)

        row_vnc = tk.Frame(self.tab_auto, bg=MT_BG_ALT)
        row_vnc.pack(fill="x")

        self.var_vnc = tk.BooleanVar(value=False)
        ttk.Checkbutton(row_vnc, text="VNC / Remote Desktop Throttling (enforce min 25ms key delay)",
                        variable=self.var_vnc, command=self._update_automation_tab_badge).pack(side="left")

        # 5. Live Execution Footer
        exec_card = self._make_card(container, padx=12, pady=10)
        exec_card.pack(fill="x")

        self.prog_bar = ttk.Progressbar(exec_card, style="Gold.Horizontal.TProgressbar", mode="determinate")
        self.prog_bar.pack(fill="x", pady=(0, 6))

        status_row = tk.Frame(exec_card, bg=MT_BG_ALT)
        status_row.pack(fill="x", pady=(0, 8))

        self.lbl_status = tk.Label(status_row, text="● Ready", font=("Segoe UI", 10, "bold"), bg=MT_BG_ALT, fg=MT_ACCENT)
        self.lbl_status.pack(side="left")

        self.lbl_progress_detail = tk.Label(status_row, text="Ctrl+F12 Start · F9 Pause · Esc Stop",
                                            font=("Segoe UI", 8), bg=MT_BG_ALT, fg=MT_SUB)
        self.lbl_progress_detail.pack(side="right")

        btn_actions = tk.Frame(exec_card, bg=MT_BG_ALT)
        btn_actions.pack(fill="x")

        self.btn_start = ttk.Button(btn_actions, text="▶  START TYPING (Ctrl+F12)", style="Primary.TButton", command=self.trigger_start_current)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=4)

        self.btn_pause = ttk.Button(btn_actions, text="‖  Pause (F9)", style="Warning.TButton", command=self.toggle_pause)
        self.btn_pause.pack(side="left", padx=(0, 6), ipady=4)

        self.btn_stop = ttk.Button(btn_actions, text="■  STOP (Esc)", style="Danger.TButton", command=self.trigger_abort)
        self.btn_stop.pack(side="left", ipady=4)

    # -----------------------------------------------------------------------
    # Event Handlers & Utility Functions
    # -----------------------------------------------------------------------

    def _set_status(self, text, color=MT_ACCENT):
        self.after(0, lambda: self.lbl_status.config(text=text, fg=color))

    def _select_mode(self, mode_val):
        self.var_mode.set(mode_val)
        self.on_mode_change()

    def _update_mode_pills(self):
        active = self.var_mode.get()
        for val, btn in self.mode_buttons.items():
            if val == active:
                btn.config(bg=MT_MAIN, fg=MT_TEXT, activebackground=MT_MAIN_HOVER, activeforeground=MT_TEXT)
            else:
                btn.config(bg=MT_BG_INPUT, fg=MT_SUB, activebackground=MT_BORDER, activeforeground=MT_TEXT)

    def _refresh_model_status(self):
        if self.typist_engine.ai_profile:
            name = os.path.basename(self.typist_engine.ai_profile_path or "typing_profile.json")
            summary = self.typist_engine.get_profile_summary()
            self.lbl_model_status.config(text=f"✓ Loaded {name} ({summary})", fg=MT_ACCENT)
        elif self.typist_engine.last_error:
            self.lbl_model_status.config(text=f"⚠ {self.typist_engine.last_error}", fg=MT_ERROR)
        else:
            self.lbl_model_status.config(text="No AI model loaded — enter a typing_profile.json path or click Browse.", fg=MT_SUB)

    def _update_automation_tab_badge(self):
        has_win = bool(self.ent_target_win.get().strip())
        has_vnc = bool(self.var_vnc.get())
        try:
            repeat_val = int(self.spn_repeat.get() or 1)
        except ValueError:
            repeat_val = 1
        active = has_win or has_vnc or repeat_val != 1
        label = "  Automation & Window •  " if active else "  Automation & Window  "
        self.notebook.tab(self.tab_auto, text=label)

    def _clear_target_window(self):
        self.ent_target_win.delete(0, tk.END)
        self._update_automation_tab_badge()

    def open_monkeytype_collector(self):
        MonkeytypeCollectorModal(self)

    def load_ai_profile_from_entry(self, switch_mode=True):
        raw_path = self.var_model_path.get().strip()
        success = self.typist_engine.load_ai_profile(raw_path)
        if success:
            resolved = self.typist_engine.ai_profile_path
            self.var_model_path.set(resolved)
            self.db.set_setting('ai_profile_path', resolved)
            if switch_mode:
                self.var_mode.set("AI_MODEL")
            self._refresh_model_status()
            self.on_mode_change()
            self.lbl_status.config(text=f"● AI Model Loaded ({os.path.basename(resolved)})", fg=MT_ACCENT)
        else:
            self._refresh_model_status()
            self.on_mode_change()
            messagebox.showerror("AI Model Load Error", self.typist_engine.last_error or "Could not load the specified AI profile JSON file.")

    def load_ai_profile_dialog(self):
        current = self.var_model_path.get().strip().strip('"').strip("'")
        initial_dir = os.path.dirname(current) if current and os.path.exists(os.path.dirname(current)) else os.getcwd()
        path = filedialog.askopenfilename(
            title="Select AI Typing Profile (typing_profile.json)",
            initialdir=initial_dir,
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )
        if path:
            self.var_model_path.set(path)
            self.load_ai_profile_from_entry(switch_mode=True)

    def update_char_count(self, event=None):
        text = self.txt_payload.get("1.0", tk.END).rstrip('\n')
        chars = len(text)
        words = len(text.split()) if text.strip() else 0
        lines = text.count('\n') + 1 if text else 0
        self.lbl_counts.config(text=f"{chars} chars · {words} words · {lines} line{'s' if lines != 1 else ''}")

    def update_slider_labels(self, _=None):
        wpm = int(self.sld_wpm.get())
        wpm_str = "Uncapped" if wpm >= 200 else f"{wpm} WPM"
        self.lbl_wpm_val.config(text=wpm_str)

        err = round(self.sld_error.get(), 1)
        self.lbl_error_val.config(text=f"{err} / 10")

        delay = int(self.sld_delay.get())
        self.lbl_delay_val.config(text=f"{delay}s")

    def on_mode_change(self):
        self._update_mode_pills()
        mode = self.var_mode.get()
        if mode == "PASTE":
            self.sld_wpm.state(['disabled'])
            self.sld_error.state(['disabled'])
            self.lbl_wpm_val.config(text="Instant")
            self.lbl_error_val.config(text="None")
        elif mode == "TURBO":
            self.sld_wpm.state(['disabled'])
            self.sld_error.state(['disabled'])
            self.lbl_wpm_val.config(text="Max Turbo")
            self.lbl_error_val.config(text="None")
        elif mode == "AI_MODEL":
            self.sld_wpm.state(['!disabled'])
            self.sld_error.state(['!disabled'])
            if not self.typist_engine.ai_profile:
                self.lbl_wpm_val.config(text="No Model")
            else:
                self.lbl_wpm_val.config(text=f"{int(self.sld_wpm.get())} (AI)")
            self.lbl_error_val.config(text=f"{round(self.sld_error.get(), 1)} / 10")
        else:
            self.sld_wpm.state(['!disabled'])
            self.sld_error.state(['!disabled'])
            self.update_slider_labels()

    def insert_macro_tag(self, tag):
        self.txt_payload.insert(tk.INSERT, tag)
        self.update_char_count()

    def clear_payload(self):
        self.txt_payload.delete("1.0", tk.END)
        self.update_char_count()

    def paste_from_clipboard(self):
        try:
            clip = self.clipboard_get()
            self.txt_payload.insert(tk.INSERT, clip)
            self.update_char_count()
        except Exception:
            pass

    def load_payload_from_file(self):
        path = filedialog.askopenfilename(
            title="Load Script / Code File",
            filetypes=[("Text & Code Files", "*.txt *.py *.sql *.sh *.json *.csv *.md *.bat *.ps1"), ("All Files", "*.*")]
        )
        if path:
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                    content = fh.read()
                self.txt_payload.delete("1.0", tk.END)
                self.txt_payload.insert(tk.END, content)
                self.update_char_count()
                filename = os.path.basename(path)
                self.lbl_status.config(text=f"● Loaded file: {filename}", fg=MT_ACCENT)
            except Exception as e:
                messagebox.showerror("File Error", f"Could not read file: {e}")

    def pick_target_window(self):
        def countdown(remaining):
            if remaining > 0:
                self.lbl_status.config(text=f"● Switch to your target window now... ({remaining}s)", fg=MT_ACCENT)
                self.after(1000, countdown, remaining - 1)
            else:
                title = get_active_window_title()
                if title:
                    self.ent_target_win.delete(0, tk.END)
                    self.ent_target_win.insert(0, title)
                    self._update_automation_tab_badge()
                    self.lbl_status.config(text=f"● Captured window: '{title[:30]}'", fg=MT_ACCENT)
                else:
                    self.lbl_status.config(text="● No specific window detected (matches any)", fg=MT_SUB)

        countdown(3)

    def play_audio(self, sound_type):
        if not self.var_sound.get() or not winsound:
            return
        def _play():
            try:
                if sound_type == 'countdown':
                    winsound.Beep(900, 80)
                elif sound_type == 'start':
                    winsound.Beep(1400, 160)
                elif sound_type == 'complete':
                    winsound.Beep(1200, 100)
                    winsound.Beep(1600, 150)
                elif sound_type == 'abort':
                    winsound.Beep(450, 250)
                elif sound_type == 'pause':
                    winsound.Beep(700, 120)
            except Exception:
                pass
        threading.Thread(target=_play, daemon=True).start()

    # -----------------------------------------------------------------------
    # Script Management (Save, Load, Edit, Delete, Export, Import)
    # -----------------------------------------------------------------------

    def reset_to_new_script(self):
        self.current_loaded_script_id = None
        self.cbo_scripts.set('')
        self.txt_payload.delete("1.0", tk.END)
        self.sld_wpm.set(60)
        self.sld_delay.set(5)
        self.sld_error.set(0)
        self.var_vnc.set(False)
        self.var_mode.set("HUMAN")
        self.spn_repeat.set(1)
        self.ent_target_win.delete(0, tk.END)
        self.ent_shortcut.delete(0, tk.END)
        self.ent_shortcut.insert(0, "F1")
        self.update_slider_labels()
        self.on_mode_change()
        self._update_automation_tab_badge()
        self.update_char_count()
        self.lbl_status.config(text="● New script profile created", fg=MT_ACCENT)

    def refresh_script_list(self):
        scripts = self.db.fetch_all_scripts()
        self.script_data = {row[1]: row for row in scripts}
        titles = list(self.script_data.keys())
        self.cbo_scripts['values'] = titles
        if titles and not self.current_loaded_script_id:
            self.cbo_scripts.current(0)
            self.on_script_selected()
        self.rebuild_shortcut_map()

    def on_script_selected(self, _=None):
        title = self.cbo_scripts.get()
        if title in self.script_data:
            row = self.script_data[title]
            self._load_script_tuple(row)

    def _load_script_tuple(self, row):
        self.current_loaded_script_id = row[0]
        self.txt_payload.delete("1.0", tk.END)
        self.txt_payload.insert(tk.END, row[2] or "")
        self.sld_wpm.set(row[3] if len(row) > 3 else 60)
        self.sld_delay.set(row[4] if len(row) > 4 else 5)
        self.sld_error.set(row[5] if len(row) > 5 else 0)
        self.var_vnc.set(bool(row[6]) if len(row) > 6 else False)

        shortcut = row[7] if len(row) > 7 and row[7] else "F1"
        self.ent_shortcut.delete(0, tk.END)
        self.ent_shortcut.insert(0, shortcut)

        mode = row[8] if len(row) > 8 and row[8] else "HUMAN"
        self.var_mode.set(mode)

        repeat = row[9] if len(row) > 9 and row[9] is not None else 1
        self.spn_repeat.set(repeat)

        target_win = row[11] if len(row) > 11 and row[11] else ""
        self.ent_target_win.delete(0, tk.END)
        self.ent_target_win.insert(0, target_win)

        self.update_slider_labels()
        self.on_mode_change()
        self._update_automation_tab_badge()
        self.update_char_count()

    def save_current_script(self):
        payload = self.txt_payload.get("1.0", tk.END).strip()
        if not payload:
            messagebox.showwarning("Empty Payload", "Please enter some text or script payload to save.")
            return

        shortcut = self.ent_shortcut.get().strip() or "F1"
        mode = self.var_mode.get()
        wpm = int(self.sld_wpm.get())
        start_delay = int(self.sld_delay.get())
        error_rate = float(self.sld_error.get())
        vnc = int(self.var_vnc.get())
        raw_repeat = str(self.spn_repeat.get()).strip()
        repeat_count = int(raw_repeat) if raw_repeat else 1
        target_win = self.ent_target_win.get().strip()

        existing_title = self.cbo_scripts.get().strip()
        if self.current_loaded_script_id and existing_title in self.script_data:
            title = existing_title
            self.db.update_script(
                self.current_loaded_script_id, title, payload, wpm, start_delay,
                error_rate, vnc, shortcut, mode, repeat_count, 1.0, target_win
            )
            msg = f"Updated existing script '{title}'"
        else:
            first_line = payload.split('\n')[0][:25].strip()
            title = f"Script {len(self.script_data) + 1} ({first_line}...)"
            new_id = self.db.save_script(
                title, payload, wpm, start_delay, error_rate, vnc, shortcut,
                mode, repeat_count, 1.0, target_win
            )
            self.current_loaded_script_id = new_id
            msg = f"Saved as new script '{title}'"

        self.refresh_script_list()
        self.cbo_scripts.set(title)
        self.lbl_status.config(text=f"● {msg}", fg=MT_ACCENT)
        messagebox.showinfo("Saved", msg)

    def open_saved_text_window(self):
        win = tk.Toplevel(self)
        win.title("Stored Texts & Script Library")
        win.geometry("820x480")
        win.configure(bg=MT_BG)
        win.transient(self)
        win.grab_set()

        top_f = tk.Frame(win, bg=MT_BG, padx=10, pady=10)
        top_f.pack(fill="x")

        tk.Label(top_f, text="🔍 Search:", bg=MT_BG, fg=MT_ACCENT, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        ent_search = tk.Entry(top_f, width=30, bg=MT_BG_ALT, fg=MT_TEXT, insertbackground=MT_TEXT,
                              relief="flat", highlightbackground=MT_BORDER, highlightthickness=1)
        ent_search.pack(side="left", padx=(0, 10), ipady=3)

        btn_exp = ttk.Button(top_f, text="📤 Export JSON", style="Secondary.TButton")
        btn_exp.pack(side="right", padx=(4, 0))

        btn_imp = ttk.Button(top_f, text="📥 Import JSON", style="Secondary.TButton")
        btn_imp.pack(side="right")

        tree_f = tk.Frame(win, bg=MT_BG, padx=10)
        tree_f.pack(fill="both", expand=True)

        cols = ("id", "title", "shortcut", "wpm", "mode", "repeat", "target", "snippet")
        tree = ttk.Treeview(tree_f, columns=cols, show="headings", selectmode="browse")
        tree.heading("id", text="ID")
        tree.heading("title", text="Title")
        tree.heading("shortcut", text="Shortcut")
        tree.heading("wpm", text="WPM")
        tree.heading("mode", text="Mode")
        tree.heading("repeat", text="Repeat")
        tree.heading("target", text="Target Window")
        tree.heading("snippet", text="Payload Snippet")

        tree.column("id", width=40, anchor="center")
        tree.column("title", width=160, anchor="w")
        tree.column("shortcut", width=70, anchor="center")
        tree.column("wpm", width=60, anchor="center")
        tree.column("mode", width=90, anchor="center")
        tree.column("repeat", width=55, anchor="center")
        tree.column("target", width=110, anchor="w")
        tree.column("snippet", width=210, anchor="w")

        tree_scroll = ttk.Scrollbar(tree_f, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=tree_scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        all_scripts = self.db.fetch_all_scripts()

        def populate_tree(filter_text=""):
            tree.delete(*tree.get_children())
            ft = filter_text.lower().strip()
            for row in all_scripts:
                row_id, title, payload = row[0], row[1], row[2] or ""
                wpm = row[3] if len(row) > 3 else 60
                shortcut = row[7] if len(row) > 7 and row[7] else "F1"
                mode = row[8] if len(row) > 8 and row[8] else "HUMAN"
                repeat = row[9] if len(row) > 9 and row[9] else 1
                target = row[11] if len(row) > 11 and row[11] else "Any"
                snippet = payload.replace('\n', ' ')[:75]

                if not ft or ft in title.lower() or ft in payload.lower() or ft in shortcut.lower():
                    tree.insert("", tk.END, values=(row_id, title, shortcut, wpm, mode, repeat, target, snippet))

        populate_tree()
        ent_search.bind("<KeyRelease>", lambda e: populate_tree(ent_search.get()))

        btn_bar = tk.Frame(win, bg=MT_BG, padx=10, pady=10)
        btn_bar.pack(fill="x")

        def load_selected():
            selected = tree.selection()
            if not selected:
                return
            item = tree.item(selected[0], 'values')
            selected_id = int(item[0])
            for row in all_scripts:
                if row[0] == selected_id:
                    self._load_script_tuple(row)
                    self.cbo_scripts.set(row[1])
                    win.destroy()
                    self.lbl_status.config(text=f"● Loaded '{row[1]}' into workspace", fg=MT_ACCENT)
                    break

        def delete_selected():
            selected = tree.selection()
            if not selected:
                return
            item = tree.item(selected[0], 'values')
            selected_id = int(item[0])
            title = item[1]
            if messagebox.askyesno("Delete Script", f"Are you sure you want to delete '{title}'?"):
                self.db.delete_script(selected_id)
                nonlocal all_scripts
                all_scripts = self.db.fetch_all_scripts()
                populate_tree(ent_search.get())
                self.refresh_script_list()

        def export_json():
            path = filedialog.asksaveasfilename(
                title="Export Scripts to JSON",
                defaultextension=".json",
                filetypes=[("JSON Files", "*.json")]
            )
            if path:
                try:
                    data_str = self.db.export_all_to_json()
                    with open(path, 'w', encoding='utf-8') as fh:
                        fh.write(data_str)
                    messagebox.showinfo("Export Successful", f"Saved scripts backup to {os.path.basename(path)}")
                except Exception as e:
                    messagebox.showerror("Export Failed", str(e))

        def import_json():
            path = filedialog.askopenfilename(
                title="Import Scripts from JSON",
                filetypes=[("JSON Files", "*.json")]
            )
            if path:
                try:
                    with open(path, 'r', encoding='utf-8') as fh:
                        content = fh.read()
                    imported_count = self.db.import_from_json(content)
                    nonlocal all_scripts
                    all_scripts = self.db.fetch_all_scripts()
                    populate_tree(ent_search.get())
                    self.refresh_script_list()
                    messagebox.showinfo("Import Successful", f"Successfully imported {imported_count} script(s)!")
                except Exception as e:
                    messagebox.showerror("Import Failed", f"Invalid JSON format: {e}")

        tree.bind("<Double-1>", lambda e: load_selected())
        btn_exp.config(command=export_json)
        btn_imp.config(command=import_json)

        ttk.Button(btn_bar, text="▶ Load into Workspace", style="Primary.TButton", command=load_selected).pack(side="left", padx=(0, 6))
        ttk.Button(btn_bar, text="🗑️ Delete Selected", style="Danger.TButton", command=delete_selected).pack(side="left", padx=(0, 6))
        ttk.Button(btn_bar, text="Close", style="Secondary.TButton", command=win.destroy).pack(side="right")

    # -----------------------------------------------------------------------
    # Global Hotkeys Listener
    # -----------------------------------------------------------------------

    def _setup_hotkey_listener(self):
        self.hotkey_trigger = {Key.ctrl, Key.f12}

        def on_press(key):
            if self._simulating_key:
                return

            key_norm = normalize_key(key)
            self.current_keys.add(key_norm)

            if key == Key.esc and self.is_typing:
                self.trigger_abort()
                return

            if key == Key.f9 and self.is_typing:
                self.toggle_pause()
                return

            if all(k in self.current_keys for k in self.hotkey_trigger):
                if not self.is_typing:
                    threading.Thread(target=self.start_typing_sequence, daemon=True).start()
                return

            for combo, script_row in self.script_shortcuts.items():
                if combo.issubset(self.current_keys) and not self.is_typing:
                    threading.Thread(target=self.run_script_shortcut, args=(script_row,), daemon=True).start()
                    break

        def on_release(key):
            if self._simulating_key:
                return
            key_norm = normalize_key(key)
            try:
                self.current_keys.remove(key_norm)
            except KeyError:
                pass

        self.hotkey_listener = Listener(on_press=on_press, on_release=on_release)
        self.hotkey_listener.daemon = True
        self.hotkey_listener.start()

    def parse_shortcut(self, shortcut_str):
        if not shortcut_str or not shortcut_str.strip():
            return None
        parts = [p.strip().upper() for p in shortcut_str.split('+') if p.strip()]
        if not parts:
            return None
        keys = set()
        for part in parts:
            if part in FUNCTION_KEY_NAMES:
                keys.add(getattr(Key, FUNCTION_KEY_NAMES[part]))
            elif part in MODIFIER_KEY_NAMES:
                keys.add(getattr(Key, MODIFIER_KEY_NAMES[part]))
            else:
                return None
        return frozenset(keys)

    def rebuild_shortcut_map(self):
        self.script_shortcuts = {}
        for row in self.script_data.values():
            shortcut_str = row[7] if len(row) > 7 else None
            combo = self.parse_shortcut(shortcut_str)
            if combo and combo != self.hotkey_trigger:
                self.script_shortcuts[combo] = row

    # -----------------------------------------------------------------------
    # Typing Execution Engine & Controls
    # -----------------------------------------------------------------------

    def trigger_start_current(self):
        if not self.is_typing:
            threading.Thread(target=self.start_typing_sequence, daemon=True).start()

    def trigger_abort(self):
        if self.is_typing:
            self.stop_requested.set()
            self._set_status("● Stopping typing sequence...", MT_ERROR)
            self.play_audio('abort')

    def toggle_pause(self):
        if not self.is_typing:
            return
        if not self.is_paused:
            self.is_paused = True
            self.pause_requested.set()
            self._set_status("‖ PAUSED (Press F9 or Resume)", "#B45309")
            self.after(0, lambda: self.btn_pause.config(text="▶ Resume (F9)", style="Primary.TButton"))
            self.play_audio('pause')
        else:
            self.is_paused = False
            self.pause_requested.clear()
            self._set_status("● Typing in progress...", MT_ACCENT)
            self.after(0, lambda: self.btn_pause.config(text="‖ Pause (F9)", style="Warning.TButton"))

    def check_window_focus(self, target_title):
        if not target_title or not target_title.strip():
            return True
        curr = get_active_window_title().lower()
        return target_title.lower() in curr

    def start_typing_sequence(self):
        raw_payload = self.txt_payload.get("1.0", tk.END).rstrip('\n')
        if not raw_payload:
            self._set_status("● Error: Payload is empty!", MT_ERROR)
            return

        wpm = int(self.sld_wpm.get())
        start_delay = int(self.sld_delay.get())
        error_rate = float(self.sld_error.get())
        vnc = self.var_vnc.get()
        mode = self.var_mode.get()
        raw_repeat = str(self.spn_repeat.get()).strip()
        repeat_count = int(raw_repeat) if raw_repeat else 1
        target_win = self.ent_target_win.get().strip()

        self._execute_typing(raw_payload, wpm, start_delay, error_rate, vnc, mode, repeat_count, target_win)

    def run_script_shortcut(self, script_row):
        if self.is_typing:
            return
        _id, _title, payload, wpm, start_delay, error_rate, vnc, _shortcut = script_row[:8]
        mode = script_row[8] if len(script_row) > 8 else "HUMAN"
        repeat_count = script_row[9] if len(script_row) > 9 and script_row[9] is not None else 1
        target_win = script_row[11] if len(script_row) > 11 else ""

        self.after(0, lambda: self._load_script_tuple(script_row))
        self._execute_typing(payload, int(wpm), int(start_delay), float(error_rate),
                             bool(vnc), mode, int(repeat_count), target_win)

    def _execute_typing(self, raw_payload, wpm, start_delay, error_rate, vnc, mode, repeat_count, target_win):
        self.is_typing = True
        self.is_paused = False
        self.stop_requested.clear()
        self.pause_requested.clear()

        self.after(0, lambda: self.btn_start.config(state=['disabled']))
        self.after(0, lambda: self.btn_pause.config(text="‖ Pause (F9)", style="Warning.TButton"))
        self.after(0, lambda: self.prog_bar.config(value=0))

        # Countdown
        for remaining in range(start_delay, 0, -1):
            if self.stop_requested.is_set():
                break
            self._set_status(f"⏳ Starting in {remaining}s... Focus target window!", MT_ACCENT)
            self.play_audio('countdown')
            for _ in range(10):
                if self.stop_requested.is_set():
                    break
                time.sleep(0.1)

        if self.stop_requested.is_set():
            self._finish_execution("Aborted during countdown", success=False)
            return

        if not self.check_window_focus(target_win):
            self._finish_execution(f"Target window '{target_win}' was not in focus", success=False)
            return

        mode_desc = "AI Keystroke Dynamics" if mode == 'AI_MODEL' else ("Instant Paste" if mode == 'PASTE' else "Typing")
        self._set_status(f"● {mode_desc} in progress...", MT_ACCENT)
        self.play_audio('start')

        self._safe_release_modifiers()

        loop_count = 0
        infinite = (repeat_count <= 0)

        while (infinite or loop_count < repeat_count) and not self.stop_requested.is_set():
            loop_count += 1
            loop_prefix = f"[Loop {loop_count}/{repeat_count}] " if repeat_count > 1 else ""

            expanded_text = self.macro_engine.expand_dynamic_variables(raw_payload, lambda: self.clipboard_get())

            if mode == 'PASTE':
                if not self.check_window_focus(target_win):
                    self._finish_execution(f"Target window lost focus", success=False)
                    return

                try:
                    self.clipboard_clear()
                    self.clipboard_append(expanded_text)
                    self.update()
                except Exception:
                    pass

                time.sleep(0.05)
                self._simulating_key = True
                try:
                    self.keyboard.press(Key.ctrl)
                    self.keyboard.press('v')
                    time.sleep(0.02)
                    self.keyboard.release('v')
                    self.keyboard.release(Key.ctrl)
                finally:
                    self._simulating_key = False

                self.after(0, lambda: self.prog_bar.config(value=100))
                time.sleep(0.1)
            else:
                tokens = self.macro_engine.tokenize(expanded_text)
                total_tokens = len(tokens)
                prev_char = '^'

                for idx, token in enumerate(tokens, start=1):
                    if self.stop_requested.is_set():
                        break

                    while self.pause_requested.is_set():
                        if self.stop_requested.is_set():
                            break
                        time.sleep(0.1)

                    if self.stop_requested.is_set():
                        break

                    if not self.check_window_focus(target_win):
                        self._set_status(f"‖ Paused: Target window '{target_win}' lost focus. Refocus to continue...", MT_ERROR)
                        while not self.check_window_focus(target_win):
                            if self.stop_requested.is_set():
                                break
                            time.sleep(0.2)
                        if self.stop_requested.is_set():
                            break
                        self._set_status("● Typing in progress...", MT_ACCENT)

                    token_type = token['type']
                    if token_type == 'DELAY':
                        delay_secs = token['ms'] / 1000.0
                        time.sleep(delay_secs)

                    elif token_type == 'SPECIAL_KEY':
                        spec_key = token['key']
                        self._simulating_key = True
                        try:
                            self.keyboard.press(spec_key)
                            time.sleep(0.015)
                            self.keyboard.release(spec_key)
                        finally:
                            self._simulating_key = False
                        time.sleep(0.04)

                    elif token_type == 'CHAR':
                        ch = token['char']
                        if mode in ('HUMAN', 'AI_MODEL') and error_rate > 0 and ch.isalpha() and random.random() < (error_rate / 10.0):
                            wrong_ch = self.typist_engine.get_neighbor_key(ch)
                            self._press_char(wrong_ch)
                            time.sleep(random.uniform(0.06, 0.14))
                            self._press_key(Key.backspace)
                            time.sleep(random.uniform(0.08, 0.18))

                        self._press_char(ch)

                        delay = self.typist_engine.calculate_char_delay(prev_char, ch, wpm, error_rate, vnc, mode)
                        time.sleep(delay)
                        prev_char = ch

                    if idx % 5 == 0 or idx == total_tokens:
                        pct = int((idx / max(1, total_tokens)) * 100)
                        self.after(0, lambda p=pct, i=idx, t=total_tokens, lp=loop_prefix: self._update_progress(p, f"{lp}{i}/{t} ({p}%)"))

            if not self.stop_requested.is_set() and (infinite or loop_count < repeat_count):
                time.sleep(1.0)

        if self.stop_requested.is_set():
            self._finish_execution("Typing aborted by user (Esc)", success=False)
        else:
            self._finish_execution("Typing complete! Ready", success=True)

    def _press_char(self, ch):
        self._simulating_key = True
        try:
            if ch == '\n':
                self.keyboard.press(Key.enter)
                self.keyboard.release(Key.enter)
            elif ch == '\t':
                self.keyboard.press(Key.tab)
                self.keyboard.release(Key.tab)
            else:
                self.keyboard.press(ch)
                self.keyboard.release(ch)
        finally:
            self._simulating_key = False

    def _press_key(self, key):
        self._simulating_key = True
        try:
            self.keyboard.press(key)
            self.keyboard.release(key)
        finally:
            self._simulating_key = False

    def _safe_release_modifiers(self):
        self._simulating_key = True
        try:
            for k in (Key.shift, Key.shift_r, Key.ctrl, Key.ctrl_r, Key.alt, Key.alt_r):
                try:
                    self.keyboard.release(k)
                except Exception:
                    pass
        finally:
            self._simulating_key = False

    def _update_progress(self, percentage, detail_str):
        self.prog_bar.config(value=percentage)
        self.lbl_progress_detail.config(text=f"Progress: {detail_str}")

    def _finish_execution(self, status_msg, success=True):
        self.is_typing = False
        self.is_paused = False
        color = MT_ACCENT if success else MT_ERROR
        self.after(0, lambda: self.lbl_status.config(text=f"● {status_msg}", fg=color))
        self.after(0, lambda: self.btn_start.config(state=['!disabled']))
        self.after(0, lambda: self.btn_pause.config(text="‖ Pause (F9)", style="Warning.TButton"))
        if success:
            self.play_audio('complete')
            self.after(0, lambda: self.prog_bar.config(value=100))
        else:
            self.play_audio('abort')


# ---------------------------------------------------------------------------
# Application Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = AutoTyperApp()
    app.mainloop()
