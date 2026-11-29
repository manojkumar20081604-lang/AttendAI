"""
Unit Tests for AttendAI
"""

import pytest
import sqlite3
import sys
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
import database


class TestDatabaseFunctions:
    """Test database operations"""
    
    def test_init_database(self, test_db):
        """Test database initialization"""
        database.init_database()
        conn = sqlite3.connect(str(test_db))
        c = conn.cursor()
        c.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in c.fetchall()]
        conn.close()
        
        assert 'batches' in tables
        assert 'people' in tables
        assert 'attendance' in tables
        assert 'settings' in tables
    
    def test_add_person(self, test_db):
        """Test adding a person"""
        person_id = database.add_person("Test User", "student", "TEST001")
        
        assert person_id is not None
        assert person_id > 0
        
        conn = sqlite3.connect(str(test_db))
        c = conn.cursor()
        c.execute("SELECT name, role, roll_number FROM people WHERE id=?", (person_id,))
        result = c.fetchone()
        conn.close()
        
        assert result is not None
        assert result[0] == "Test User"
        assert result[1] == "student"
        assert result[2] == "TEST001"
    
    def test_get_active_people(self, test_db):
        """Test retrieving active people"""
        database.add_person("User 1", "student", "ROLL001")
        database.add_person("User 2", "teacher", "TEACH001")
        
        people = database.get_active_people()
        
        assert len(people) >= 2
        names = [p['name'] for p in people]
        assert "User 1" in names
        assert "User 2" in names
    
    def test_mark_attendance_success(self, test_db):
        """Test marking attendance successfully"""
        database.add_person("Test Student", "student", "STU001")
        
        result = database.mark_attendance("Test Student", "STU001")
        
        assert result is True
        
        attendance = database.get_today_attendance()
        assert len(attendance) >= 1
        names = [a['name'] for a in attendance]
        assert "Test Student" in names
    
    def test_mark_attendance_duplicate(self, test_db):
        """Test duplicate attendance prevention"""
        database.add_person("Test Student", "student", "STU001")
        
        result1 = database.mark_attendance("Test Student", "STU001")
        result2 = database.mark_attendance("Test Student", "STU001")
        
        assert result1 is True
        assert result2 is False
    
    def test_remove_person(self, test_db):
        """Test removing a person"""
        assert database.add_person("To Remove", "student", "REM001") is not None
        
        database.remove_person("To Remove")
        
        people = database.get_active_people()
        names = [p['name'] for p in people]
        assert "To Remove" not in names
    
    def test_attendance_summary(self, test_db):
        """Test attendance summary"""
        database.add_person("Summary Test 1", "student", "SUM001")
        database.add_person("Summary Test 2", "student", "SUM002")
        
        database.mark_attendance("Summary Test 1", "SUM001")
        database.mark_attendance("Summary Test 2", "SUM002")
        
        today = date.today().isoformat()
        summary = database.get_attendance_by_date_range(today, today)
        
        assert len(summary) >= 2
    
    def test_log_movement(self, test_db):
        """Test movement logging"""
        database.add_person("Movement Test", "student", "MOV001")
        
        database.log_movement("Movement Test", "student", "entry")
        
        movement = database.get_today_movement()
        assert len(movement) >= 1
    
    def test_save_alert(self, test_db):
        """Test saving alerts"""
        alert_db_id, alert_id = database.save_alert("/test/image.jpg", "/test/report.pdf", "Test Location")
        
        assert alert_id is not None
        assert alert_db_id is not None
        
        alerts = database.get_recent_alerts(1)
        assert len(alerts) >= 1
    
    def test_settings(self, test_db):
        """Test settings get/set"""
        database.set_setting("test_key", "test_value")
        value = database.get_setting("test_key")
        
        assert value == "test_value"
    
    def test_stats(self, test_db):
        """Test statistics function"""
        database.add_person("Stats Test", "student", "STAT001")
        database.mark_attendance("Stats Test", "STAT001")
        
        stats = database.get_stats()
        
        assert 'present_today' in stats
        assert 'total_people' in stats
        assert 'total_students' in stats
        assert stats['total_students'] >= 1
    
    def test_person_attendance_rate_90_days(self, test_db):
        """Working days must stay realistic for long periods (regression)"""
        person_id = database.add_person("Rate Test", "student", "RATE001")
        
        rate = database.get_person_attendance_rate(person_id, days=90)
        
        assert rate['present_days'] == 0
        assert 60 <= rate['working_days'] <= 70
    
    def test_reactivate_soft_deleted_person(self, test_db):
        """Re-registering a removed person should reactivate the old row"""
        database.create_batch()
        person_id = database.add_person("ReAdd Test", "student", "RE001")
        assert person_id is not None
        
        database.remove_person("ReAdd Test")
        assert database.get_person_by_name("ReAdd Test") is None
        
        new_id = database.add_person("ReAdd Test", "student", "RE002")
        
        assert new_id == person_id
        person = database.get_person_by_name("ReAdd Test")
        assert person['roll_number'] == "RE002"
    
    def test_alert_ids_are_unique(self, test_db):
        """Alerts created in the same second must not collide"""
        first_db_id, first_alert_id = database.save_alert("/a.jpg", "", "loc")
        second_db_id, second_alert_id = database.save_alert("/b.jpg", "", "loc")
        
        assert first_alert_id is not None
        assert second_alert_id is not None
        assert first_alert_id != second_alert_id
        assert first_db_id != second_db_id


class TestBatchFunctions:
    """Test batch operations"""
    
    def test_create_batch(self, test_db):
        """Test batch creation"""
        batch_id = database.create_batch()
        
        assert batch_id is not None
        assert batch_id > 0
        
        batch = database.get_active_batch()
        assert batch is not None
        assert batch['status'] == 'active'
    
    def test_batch_progress(self, test_db):
        """Test batch progress"""
        database.create_batch()
        
        progress = database.get_batch_progress()
        
        assert progress is not None
        assert 'days_remaining' in progress
        assert 'days_total' in progress
        assert progress['days_total'] == 30
    
    def test_close_batch(self, test_db):
        """Test batch closing"""
        batch_id = database.create_batch()
        
        database.close_batch(batch_id)
        
        batch = database.get_active_batch()
        assert batch is None
    
    def test_batch_day_flags(self, test_db):
        """is_last_day / is_expired flags follow the batch end date"""
        def insert_batch(end_date):
            conn = sqlite3.connect(str(test_db))
            conn.execute(
                "INSERT INTO batches (start_date, end_date, class_name, status) VALUES (?, ?, ?, 'active')",
                ((end_date - timedelta(days=30)).isoformat(), end_date.isoformat(), "Test Class"),
            )
            conn.commit()
            conn.close()
        
        # Day before the end: batch stays fully open
        insert_batch(date.today() + timedelta(days=1))
        progress = database.get_batch_progress()
        assert progress['days_remaining'] == 1
        assert not progress['is_last_day']
        assert not progress['is_expired']
        database.close_batch(progress['id'])
        
        # End date itself: still active so the final day can be marked
        insert_batch(date.today())
        progress = database.get_batch_progress()
        assert progress['days_remaining'] == 0
        assert progress['is_last_day']
        assert not progress['is_expired']
        database.close_batch(progress['id'])
        
        # After the end date: expired, ready to be closed by the scheduler
        insert_batch(date.today() - timedelta(days=1))
        progress = database.get_batch_progress()
        assert progress['days_remaining'] == 0
        assert progress['is_last_day']
        assert progress['is_expired']
    
    def test_create_batch_resets_reminder_milestones(self, test_db):
        """Creating a new batch clears the previous reminder milestones"""
        database.set_setting("batch_reminders_sent", "5,1")
        
        database.create_batch()
        
        assert database.get_setting("batch_reminders_sent") in ("", None)


class TestConfig:
    """Test configuration"""
    
    def test_config_loading(self):
        """Test config loads correctly"""
        assert config.DATASET_DIR is not None
        assert config.TRAINER_DIR is not None
        assert config.DB_PATH is not None
    
    def test_email_config_structure(self):
        """Test email config structure"""
        assert 'smtp_server' in config.EMAIL_CONFIG
        assert 'smtp_port' in config.EMAIL_CONFIG
        assert 'sender_email' in config.EMAIL_CONFIG
    
    def test_attendance_config_structure(self):
        """Test attendance config structure"""
        assert 'confidence_threshold' in config.ATTENDANCE_CONFIG
        assert 'camera_index' in config.ATTENDANCE_CONFIG
        assert 'samples_per_person' in config.ATTENDANCE_CONFIG


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
