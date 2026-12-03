"""
Unit Tests for Scheduler Module
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import database
import scheduler


def _set_days_remaining(days):
    """Point the active batch's end date so `days` days remain."""
    conn = database.get_connection()
    end = (date.today() + timedelta(days=days)).isoformat()
    conn.execute("UPDATE batches SET end_date=?", (end,))
    conn.commit()


class TestBatchReminders:
    """Batch-ending reminder milestone logic"""

    def test_reminder_sent_once_per_milestone(self, test_db, monkeypatch):
        calls = []
        monkeypatch.setattr(
            scheduler.email_sender,
            "send_batch_ending_reminder",
            lambda days: calls.append(days),
        )
        database.create_batch()

        _set_days_remaining(5)
        scheduler.check_batch_expiry()
        assert calls == [5]

        # Running the job again the same day must not resend
        scheduler.check_batch_expiry()
        assert calls == [5]

        _set_days_remaining(1)
        scheduler.check_batch_expiry()
        assert calls == [5, 1]

        scheduler.check_batch_expiry()
        assert calls == [5, 1]

    def test_missed_milestone_is_caught_up(self, test_db, monkeypatch):
        """If the app was down on day 5, the reminder still goes out later"""
        calls = []
        monkeypatch.setattr(
            scheduler.email_sender,
            "send_batch_ending_reminder",
            lambda days: calls.append(days),
        )
        database.create_batch()

        _set_days_remaining(3)
        scheduler.check_batch_expiry()
        assert calls == [3]

        # Outside the 5-day window: no reminder
        _set_days_remaining(10)
        scheduler.check_batch_expiry()
        assert calls == [3]

    def test_no_reminder_without_batch(self, test_db, monkeypatch):
        calls = []
        monkeypatch.setattr(
            scheduler.email_sender,
            "send_batch_ending_reminder",
            lambda days: calls.append(days),
        )

        scheduler.check_batch_expiry()
        assert calls == []


class TestBatchExpiryHandling:
    """Batch closing must never happen before the end date"""

    def test_active_batch_not_closed_early(self, test_db, monkeypatch):
        monkeypatch.setattr(
            scheduler.email_sender, "send_monthly_report", lambda p: None
        )
        monkeypatch.setattr(
            scheduler.email_sender, "send_renewal_reminder", lambda: None
        )
        monkeypatch.setattr(
            scheduler.pdf_generator, "generate_monthly_report", lambda: None
        )

        database.create_batch()
        _set_days_remaining(1)

        scheduler.handle_batch_expiry()

        assert database.get_active_batch() is not None

    def test_expired_batch_is_closed(self, test_db, monkeypatch):
        monkeypatch.setattr(
            scheduler.email_sender, "send_monthly_report", lambda p: None
        )
        monkeypatch.setattr(
            scheduler.email_sender, "send_renewal_reminder", lambda: None
        )
        monkeypatch.setattr(
            scheduler.pdf_generator, "generate_monthly_report", lambda: None
        )

        database.create_batch()
        _set_days_remaining(-1)

        scheduler.handle_batch_expiry()

        assert database.get_active_batch() is None


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
