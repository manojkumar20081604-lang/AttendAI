"""
Run continuous monitoring mode without the interactive menu.

Detects faces, marks attendance for recognized people and sends an email
alert with a captured photo whenever an unknown person is detected.

Usage:
    python run_monitoring.py
    python run_monitoring.py --headless   # no preview window
    python run_monitoring.py --demo       # no camera (UI/demo only)
"""

import argparse
import time

import config
import database
from attendance_engine import get_engine
from logger import get_logger

logger = get_logger()


def main():
    parser = argparse.ArgumentParser(
        description="Run attendance monitoring continuously"
    )
    parser.add_argument(
        "--headless", action="store_true", help="run without the camera preview window"
    )
    parser.add_argument(
        "--demo", action="store_true", help="run in demo mode (no camera)"
    )
    args = parser.parse_args()

    print("=" * 70)
    print("  ATTENDAI - MONITORING MODE")
    print("=" * 70)

    database.init_database()
    if not database.get_active_batch():
        database.create_batch()

    if not config.EMAIL_CONFIG.get("enabled", False):
        print("[WARNING] Email alerts are disabled. Set EMAIL_ENABLED=true in .env")

    engine = get_engine()
    if engine.recognizer is None:
        print(
            "[WARNING] No trained model found. Register people and run train.py first."
        )

    engine.start_camera(mode="monitoring", demo_mode=args.demo, headless=args.headless)

    print("\nMonitoring started. Press CTRL+C to stop.\n")
    try:
        while engine.running:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping monitoring...")
    finally:
        engine.stop_camera()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
