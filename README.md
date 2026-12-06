# AutoTyper & Macro Automation Studio (Offline) + AI Keystroke Dynamics

A powerful, 100% offline, privacy-first Auto-Typer and Macro Automation Studio for Windows, featuring **AI-driven Keystroke Dynamics** trained on your own personal typing habits via **Google Colab**.

---

## 🧠 AI Keystroke Dynamics & Google Colab Workflow

The application can learn and simulate your exact typing rhythm, motor habits, finger coordination, and digraph latencies:

```
┌─────────────────────────────────┐       ┌────────────────────────────────────┐
│   AutoTyper Desktop App         │       │   Google Colab Trainer             │
│   "📊 Gather Typing Data"        │ ───►  │   (Typing_Model_Trainer.ipynb)     │
│   Exports:                      │       │   Trains Neural Network Regressor  │
│   typing_dynamics_dataset.csv   │       │   on PyTorch with GPU              │
└─────────────────────────────────┘       └─────────────────┬──────────────────┘
                                                            │ Exports
                                                            ▼
                                          ┌────────────────────────────────────┐
                                          │   Portable AI Profile              │
                                          │   typing_profile.json              │
                                          └─────────────────┬──────────────────┘
                                                            │ Loaded into
                                                            ▼
                                          ┌────────────────────────────────────┐
                                          │   AutoTyper "🧠 AI Profile Model"   │
                                          │   Replicates your real typing      │
                                          └────────────────────────────────────┘
```

### 1. Gather Your Typing Data (Desktop Studio)
1. Click **"📊 Gather Typing Data"** on the main window.
2. Practice typing the suggested prompt texts (or type freely).
3. The app measures sub-millisecond telemetry:
   - **Dwell Time**: Duration a key remains pressed down.
   - **Flight Time**: Latency between consecutive keypresses.
   - **Digraph / Bigram Latencies**: Individual transitions (e.g. `t -> h`, `i -> n`, `e -> r`, punctuation pauses).
   - **Speed & Errors**: Instantaneous WPM and backspace corrections.
4. Click **"💾 Export Dataset (CSV)"** to save `typing_dynamics_dataset.csv` (or use **"✨ Synthesize Seed Data"** to immediately generate 2,500+ records).

### 2. Train Model in Google Colab (`Typing_Model_Trainer.ipynb`)
1. Open Google Colab: [colab.research.google.com](https://colab.research.google.com).
2. Click **Upload** and select [`Typing_Model_Trainer.ipynb`](file:///a:/Auto_Typer%20-%20Copy/Typing_Model_Trainer.ipynb).
3. Run the cells step-by-step:
   - **EDA Visualizations**: Generates flight/dwell distribution plots and fast vs. slow bigram bar charts.
   - **PyTorch Dual-Embedding Neural Network**: Learns nonlinear finger transitions and latency variance.
   - **Evaluation**: Simulates sentences and compares distributions against real human benchmarks.
   - **Export**: Automatically downloads the compiled, lightweight **`typing_profile.json`**.

### 3. Run AI Mode in AutoTyper
1. Place the exported `typing_profile.json` into the AutoTyper app folder (or click **"🧠 Load Profile JSON..."**).
2. Select **"🧠 AI Profile Model"** under **Typing Mode**.
3. AutoTyper will now type using your personalized neural transition timings and biological variance!

---

## 🚀 All Features Overview

### 1. 100% Offline & Private
- **Zero Network Traffic**: No remote servers, pairing codes, web polling, or cloud dependencies.
- **Local SQLite Storage**: All scripts and settings stay exclusively on your local machine (`local_autotyper.db`) with automatic schema migration.

### 2. Runtime Safety & Controls
- **Emergency Stop Hotkey**: Press **`Esc`** at any moment while typing to abort immediately.
- **Pause / Resume Hotkey**: Press **`F9`** or use the on-screen button to pause typing mid-sequence and resume when ready.
- **Start Typing Hotkey**: Press **`Ctrl+F12`** to trigger the current payload editor from any window.
- **Custom Script Shortcuts**: Assign dedicated hotkeys (e.g., `F1`, `F2`, `Ctrl+F3`) to individual saved scripts.
- **Synthetic Key Guard**: Prevents simulated keystrokes from self-triggering hotkey listeners.

### 3. Dynamic Macros & Special Key Emulation
Support for inline tags and variable expansion directly in your script payloads:
- **`{ENTER}`**: Simulates pressing the Enter / Return key.
- **`{TAB}`**: Simulates pressing the Tab key.
- **`{ESC}`**: Simulates pressing the Escape key.
- **`{BACKSPACE}` / `{DELETE}`**: Simulates backspace or delete.
- **`{UP}` / `{DOWN}` / `{LEFT}` / `{RIGHT}`**: Simulates arrow keys.
- **`{DELAY:ms}`**: Custom inline pause (e.g., `{DELAY:1000}` pauses for 1 second between commands).
- **`{DATE}`**: Injects current date (`YYYY-MM-DD`).
- **`{TIME}`**: Injects current time (`HH:MM:SS`).
- **`{DATETIME}`**: Injects full ISO timestamp.
- **`{CLIPBOARD}`**: Dynamically reads and injects the current system clipboard contents.
- **`{RANDOM_NUM:min:max}`**: Generates a random number within range (e.g., `{RANDOM_NUM:100:999}`).
- **`{UUID}`**: Generates an 8-character unique random identifier.

### 4. Five Versatile Typing Modes
- **🧠 AI Profile Model**: Uses the neural keystroke dynamics profile (`typing_profile.json`) trained in Google Colab.
- **Natural Human Typist**: Realistic keystroke variance (+/- 20% jitter), natural pauses after punctuation, and realistic typo generation with automatic backspace correction.
- **Constant Speed**: Clockwork uniform delay based strictly on target WPM (no jitter, no punctuation pauses).
- **Turbo Stream**: Maximum speed keystroke stream (1ms delay) for fast automated data entry.
- **Instant Paste**: Uses clipboard injection (`Ctrl+V`) for immediate insertion of large code blocks or documents.

### 5. Automation & Window Guard
- **Repeat / Looping**: Configure repeat counts (1 to 9999 or infinite loop) with configurable interval between runs.
- **VNC / Remote Desktop Throttling**: Automatically enforces a minimum 25ms delay to prevent dropped characters over remote desktop, VNC, IPMI, or virtual consoles.
- **Target Window Filter & Auto-Detector**:
  - Restricts keystrokes to a specific window title (e.g., `Proxmox`, `Notepad`, `Terminal`).
  - **"🎯 Pick Window" Tool**: Automatically captures your active target window title after a 3-second countdown.

### 6. Script Library & Management (CRUD)
- Full saved scripts manager with real-time search and filtering.
- **Load File...**: Quickly load files (`.txt`, `.py`, `.sh`, `.sql`, `.json`, etc.) directly into the editor.
- **Backup & Restore**: Export all scripts to JSON and import scripts back at any time.

### 7. Live Visual & Audio Feedback
- Real-time animated progress bar showing percent completion and character counts.
- Character, word, and line count statistics in the payload editor.
- Subtle audio cues (toggleable) for countdowns (3.. 2.. 1..), start chime, pause chime, and completion/abort alerts.

---

## 🛠️ Installation & Requirements

Ensure Python 3.8+ is installed.

```bash
pip install -r requirements.txt
```

### Dependencies:
- `pynput` (Keystroke simulation & global hotkey listeners)
- `pygetwindow` (Active window detection)

---

## 💻 How to Run

Launch the application directly from root:

```bash
python main.py
```

Or from the client directory:

```bash
python client/ml_client.py
```
