"""
AttendAI - one-command launcher.

Starts the desktop app, CLI, monitoring mode or web dashboard.
"""

import subprocess
import sys
from pathlib import Path

import config
import database

BASE_DIR = Path(__file__).parent


def print_header(text):
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)


def show_status():
    """Show configuration and system status."""
    database.init_database()
    stats = database.get_stats()
    batch = database.get_batch_progress()
    email = config.EMAIL_CONFIG

    print_header("SYSTEM STATUS")
    print(f"  Class:            {config.ATTENDANCE_CONFIG.get('class_name', '-')}")
    print(f"  College:          {config.ATTENDANCE_CONFIG.get('college_name', '-')}")
    print(
        f"  Registered:       {stats.get('total_people', 0)} people "
        f"({stats.get('total_students', 0)} students)"
    )
    print(f"  Present today:    {stats.get('present_today', 0)}")
    print(
        f"  Trained model:    {'READY' if config.TRAINER_FILE.exists() else 'NOT TRAINED'}"
    )
    print(f"  Email alerts:     {'ENABLED' if email.get('enabled') else 'DISABLED'}")
    print(f"  Sender email:     {email.get('sender_email') or 'NOT SET'}")
    print(f"  Class advisor:    {email.get('class_advisor_email') or 'NOT SET'}")
    print(f"  HOD:              {email.get('hod_email') or 'NOT SET'}")
    if batch:
        print(
            f"  Batch:            day {batch.get('days_elapsed')} "
            f"(ends {batch.get('end_date')})"
        )
    else:
        print("  Batch:            none active")


def run_script(script_name):
    """Run another Python entry point in this directory."""
    subprocess.run([sys.executable, str(BASE_DIR / script_name)], cwd=BASE_DIR)


def start_electron():
    """Start the Electron desktop app."""
    print_header("STARTING ELECTRON DESKTOP APP")
    electron_dir = BASE_DIR / "electron"

    if not (electron_dir / "node_modules").exists():
        print("[INFO] Installing Electron dependencies (first run)...")
        if (
            subprocess.run(["npm", "install"], cwd=electron_dir, shell=True).returncode
            != 0
        ):
            print("[ERROR] npm install failed")
            return

    subprocess.run(["npm", "start"], cwd=electron_dir, shell=True)


def main():
    print_header("ATTENDAI")

    while True:
        print("\n1. Start Electron desktop app")
        print("2. Start command-line interface")
        print("3. Start monitoring only")
        print("4. Start web dashboard")
        print("5. Show system status")
        print("0. Exit")

        choice = input("\nEnter choice (0-5): ").strip()

        if choice == "1":
            start_electron()
        elif choice == "2":
            run_script("main.py")
        elif choice == "3":
            run_script("run_monitoring.py")
        elif choice == "4":
            run_script("app.py")
        elif choice == "5":
            show_status()
        elif choice == "0":
            print("\nGoodbye!")
            return 0
        else:
            print("[ERROR] Invalid choice")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\n\nStopped")
        sys.exit(0)
