"""
Reset Script - Remove all data from AttendAI
"""

import shutil
from pathlib import Path

import config
from logger import get_logger

logger = get_logger()

DATA_DIRS = [
    config.DATASET_DIR,
    config.TRAINER_DIR,
    config.UNKNOWN_DIR,
    config.KNOWN_FACES_DIR,
    config.ATTENDANCE_DIR,
    config.REPORTS_DIR,
    config.LOGS_DIR,
]


def reset_system():
    """Remove all data and reset the system."""
    logger.warning("Starting system reset")
    print("=" * 50)
    print("  RESET ATTENDAI")
    print("=" * 50)

    confirm = (
        input(
            "\nThis will DELETE all data:\n- Registered faces\n- Trained model\n"
            "- Attendance records\n- Database\n\nAre you sure? (yes/no): "
        )
        .strip()
        .lower()
    )

    if confirm != "yes":
        logger.info("Reset cancelled by user")
        return False

    logger.info("Removing data...")

    for suffix in ("", "-shm", "-wal"):
        db_file = Path(str(config.DB_PATH) + suffix)
        if db_file.exists():
            try:
                db_file.unlink()
                logger.info(f"Removed: {db_file.name}")
            except OSError as e:
                logger.warning(f"Could not remove {db_file.name}: {e}")

    for directory in DATA_DIRS:
        if directory.exists():
            try:
                shutil.rmtree(directory, ignore_errors=True)
                logger.info(f"Removed: {directory.name}/")
            except OSError as e:
                logger.warning(f"Skipped (locked): {directory.name}/ - {e}")

    for directory in DATA_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
        logger.info(f"Created: {directory.name}/")

    logger.info("System reset complete")
    print("\n" + "=" * 50)
    print("  ALL DATA REMOVED!")
    print("=" * 50)
    return True


if __name__ == "__main__":
    reset_system()
