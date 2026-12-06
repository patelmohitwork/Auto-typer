"""
AutoTyper & Macro Automation Launcher
Run this script to launch the application.
"""
import sys
import os

# Ensure client directory is on sys.path
client_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'client')
if client_dir not in sys.path:
    sys.path.insert(0, client_dir)

from ml_client import AutoTyperApp

if __name__ == "__main__":
    app = AutoTyperApp()
    app.mainloop()
