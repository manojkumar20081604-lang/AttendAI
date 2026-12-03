"""
Attendance Engine v3 - PRODUCTION READY
======================================
- Direct frame processing (NO temp files)
- Smart face cache for speed
- Stable Haar cascade detection
- Proper label map for recognition
- Monitoring mode with email alerts for unknown persons
"""

import cv2
import numpy as np
import pickle
import threading
import time
import hashlib
import os
from datetime import datetime, date
import config
import database
import email_sender
from logger import get_logger

logger = get_logger()

# Image size for training and recognition (MUST be consistent)
IMG_SIZE = (200, 200)

print("[PRODUCTION] Attendance Engine v3 loaded")


class AttendanceEngine:
    def __init__(self):
        self.running = False
        self.camera = None
        self.recognizer = None
        self.cascade = None
        self.label_names = {}
        self.person_id_map = {}
        self.label_map = {}  # label_id -> display_name (from pickle)

        self.marked_today = set()
        self.last_seen = {}
        self.last_alert_time = {}
        self.alert_cooldown = 60

        self.mode = "idle"
        self.frame_count = 0
        self.face_lock = threading.Lock()
        self.alert_lock = threading.Lock()
        self.movement_lock = threading.Lock()
        self._camera_thread = None

        self._is_demo_mode = False
        self._is_headless = False
        self.demo_timer = 0
        self._last_reset_date = date.today()
        self._tracked_faces = {}

        # For monitoring mode unknown person alerts
        self._unknown_face_alerts = {}  # track unknown faces and their alert times
        self._unknown_alert_cooldown = (
            60  # seconds between alerts for same unknown face
        )

        self.load_resources()

    def load_resources(self):
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        if not os.path.exists(cascade_path):
            cascade_path = str(config.BASE_DIR / "haarcascade_frontalface_default.xml")
        self.cascade = cv2.CascadeClassifier(cascade_path)
        logger.info(f"Haar cascade loaded: {cascade_path}")

        # Load label map from pickle file
        self.label_map = {}
        label_map_path = config.TRAINER_DIR / "label_map.pkl"
        if label_map_path.exists():
            try:
                with open(label_map_path, "rb") as f:
                    self.label_map = pickle.load(f)
                logger.info(f"Label map loaded: {self.label_map}")
            except Exception as e:
                logger.error(f"Failed to load label map: {e}")

        # Load recognizer
        if config.TRAINER_FILE.exists():
            try:
                import cv2.face as cv2_face

                self.recognizer = cv2_face.LBPHFaceRecognizer_create()
                self.recognizer.read(str(config.TRAINER_FILE))
                logger.info("LBPH model loaded")
            except Exception as e:
                logger.error(f"Failed to load model: {e}")
                self.recognizer = None
        else:
            logger.warning("Model not trained")

        self.reload_faces()
        logger.info(f"Resources loaded - {len(self.label_names)} people")
        return True

    def reload_faces(self):
        """Reload face data and use label map from pickle."""
        with self.face_lock:
            self.label_names = {}
            self.person_id_map = {}

            # Use label map from pickle file (created by train.py)
            if self.label_map:
                for label_id, display_name in self.label_map.items():
                    # Parse "Name (roll)" or just "Name"
                    if "(" in display_name:
                        name_part = display_name.split("(")[0].strip()
                    else:
                        name_part = display_name.strip()

                    self.label_names[label_id] = {
                        "id": None,
                        "name": name_part.lower(),
                        "original_name": name_part,
                        "role": "student",
                        "roll": "",
                    }

            # Also build person_id_map for DB lookup
            try:
                people = database.get_active_people()
            except Exception as e:
                logger.error(f"Could not load people from database: {e}")
                people = []

            for person in people:
                pid = person.get("id")
                name = person.get("name", "")
                roll = person.get("roll_number", "")
                if pid and name:
                    self.person_id_map[pid] = {"name": name.lower(), "roll": roll or ""}

            names = [v["original_name"] for v in self.label_names.values()]
            logger.info(f"Loaded {len(self.label_names)} people: {names}")
            logger.info(f"Person ID map: {self.person_id_map}")

    def start_camera(self, mode="attendance", demo_mode=False, headless=False):
        if self.running:
            return

        self.running = True
        self.mode = mode
        self._is_headless = bool(headless)
        self._is_demo_mode = bool(demo_mode)
        self.demo_timer = 0

        # If a previous loop thread is still exiting, wait for it so it
        # can release the camera before we try to open it again.
        prev_thread = self._camera_thread
        if prev_thread and prev_thread.is_alive():
            prev_thread.join(timeout=3)

        if not self._is_demo_mode:
            camera_index = config.ATTENDANCE_CONFIG.get("camera_index", 0)
            self.camera = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)

            if not self.camera.isOpened():
                self.camera = cv2.VideoCapture(camera_index)
                if not self.camera.isOpened():
                    logger.error("Camera failed - demo mode")
                    self._is_demo_mode = True
            else:
                self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                for _ in range(5):
                    self.camera.read()
                logger.info("Camera ready")

        mode_str = (
            "HEADLESS"
            if self._is_headless
            else "DEMO" if self._is_demo_mode else "LIVE"
        )
        logger.info(f"Started: {mode_str} mode")
        logger.info(f"Attendance mode: {self.mode}")

        thread = threading.Thread(target=self._camera_loop, daemon=True)
        self._camera_thread = thread
        thread.start()

    def stop_camera(self):
        self.running = False
        self.mode = "idle"

        thread = self._camera_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=5)

        # The loop thread releases the camera when it exits. Only release
        # here if no loop thread is running (never started / already dead) -
        # releasing while it is mid-read crashes the process.
        if thread is None or not thread.is_alive():
            if self.camera:
                try:
                    self.camera.release()
                except Exception:
                    pass
                self.camera = None
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass

        logger.info("Camera stopped")

    def _camera_loop(self):
        camera = self.camera
        try:
            while self.running and self._camera_thread is threading.current_thread():
                if self._is_demo_mode:
                    self._demo_loop()
                    continue

                if camera is None:
                    break

                ret, frame = camera.read()
                if not ret:
                    time.sleep(0.05)
                    continue

                self.frame_count += 1

                frame_skip = max(1, config.ATTENDANCE_CONFIG.get("frame_skip", 2))
                if self.frame_count % frame_skip != 0:
                    self._show_frame(frame)
                    continue

                self._process_frame(frame)
                self._show_frame(frame)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    self.stop_camera()
                    break
        finally:
            if camera is not None:
                try:
                    camera.release()
                except Exception:
                    pass
            if self.camera is camera:
                self.camera = None

    def _process_frame(self, frame):
        if self.cascade is None:
            return

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        current_time = time.time()

        with self.face_lock:
            label_names_snapshot = dict(self.label_names)

        # Detect on full-size gray - more sensitive settings
        faces = self.cascade.detectMultiScale(
            gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)
        )

        if self.frame_count % 300 == 0:
            logger.debug(f"Faces detected: {len(faces)}")

        self._tracked_faces = {}

        for sx, sy, sw, sh in faces[:10]:
            x, y, w, h = sx, sy, sw, sh

            face_key = self._generate_face_key(x, y, w, h)
            cached = self.last_seen.get(face_key, {})
            recently_seen = current_time - cached.get("time", 0) < 3

            self._tracked_faces[face_key] = {
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "recognized": recently_seen,
                "name": cached.get("name"),
            }

        for face_key, face_data in self._tracked_faces.items():
            x, y, w, h = face_data["x"], face_data["y"], face_data["w"], face_data["h"]

            if not face_data.get("recognized", False):
                self._recognize_face(
                    frame,
                    gray,
                    x,
                    y,
                    w,
                    h,
                    face_key,
                    current_time,
                    label_names_snapshot,
                )

            color = (0, 200, 0)
            if face_key in self._tracked_faces and self._tracked_faces[face_key].get(
                "name"
            ):
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(
                    frame,
                    face_data["name"][:15],
                    (x + 4, y + h + 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.4,
                    (255, 255, 255),
                    1,
                )
            else:
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)

    def _recognize_face(
        self, frame, gray, x, y, w, h, face_key, current_time, label_names_snapshot
    ):
        self.last_seen[face_key] = {
            **self.last_seen.get(face_key, {}),
            "time": current_time,
        }

        face_roi = gray[y : y + h, x : x + w]
        if face_roi.size == 0:
            return

        face_resized = cv2.resize(face_roi, IMG_SIZE)

        if self.recognizer is None:
            logger.debug("Recognizer not loaded - skipping recognition")
            return

        try:
            label, confidence = self.recognizer.predict(face_resized)
        except Exception as e:
            logger.debug(f"Prediction error: {e}")
            return

        logger.debug(f"Prediction: label={label}, confidence={confidence}")

        # Skip invalid predictions:
        # - label=-1 means couldn't recognize
        # - confidence > 200 means not confident
        # - confidence can be inf or huge on degenerate input
        if label < 0 or confidence > 200 or np.isinf(confidence) or confidence > 1e308:
            logger.debug(f"Skipping prediction: label={label}, confidence={confidence}")

            # UNKNOWN FACE DETECTED - Send alert in monitoring mode
            if self.mode == "monitoring":
                self._handle_unknown_face(frame, x, y, w, h, confidence, current_time)

            return

        # Get name from label map
        display_name = self.label_map.get(label, None)
        if not display_name:
            logger.debug(f"Label {label} not present in label map")
            return

        # Parse name from "Name (roll)" format
        name = (
            display_name.split("(")[0].strip()
            if "(" in display_name
            else display_name.strip()
        )

        # Look up person_id and roll from database map
        person_id = None
        roll = ""
        for pid, pinfo in self.person_id_map.items():
            if pinfo["name"].lower() == name.lower():
                person_id = pid
                roll = pinfo.get("roll", "")
                break

        self._tracked_faces[face_key]["name"] = name
        self.last_seen[face_key]["name"] = name
        logger.debug(f"Recognized {name} (person_id={person_id})")

        if self.mode == "attendance":
            self._mark_attendance(
                name, roll, confidence=max(0, 100 - confidence), person_id=person_id
            )
        elif self.mode == "monitoring":
            self._log_movement(name, "student", person_id)

    def _generate_face_key(self, x, y, w, h):
        hash_input = f"{x//50}_{y//50}_{w//50}_{h//50}"
        return hashlib.md5(hash_input.encode()).hexdigest()[:12]

    def _mark_attendance(self, name, roll, confidence=None, person_id=None):
        self._check_midnight_reset()
        name_lower = name.lower()

        if name_lower in self.marked_today:
            return

        if database.mark_attendance(
            name, roll, confidence=confidence, person_id=person_id
        ):
            self.marked_today.add(name_lower)
            logger.info(f"Attendance: {name}")
        elif person_id is not None:
            # Already marked in the DB today (e.g. by a previous engine
            # session) - remember it so we do not re-query every frame.
            self.marked_today.add(name_lower)

    def _log_movement(self, name, role, person_id=None):
        with self.movement_lock:
            current_time = time.time()
            name_lower = name.lower()
            key = f"mov_{name_lower}"

            if (
                key not in self.last_seen
                or current_time - self.last_seen.get(key, {}).get("time", 0) > 30
            ):
                database.log_movement(name, role, "entry", person_id=person_id)
                self.last_seen[key] = {"time": current_time}
                logger.info(f"{name} entered")

    def _handle_unknown_face(self, frame, x, y, w, h, confidence, current_time):
        """Handle unknown/unregistered face detection in monitoring mode"""
        try:
            # Drop stale entries so the dict does not grow forever
            stale_before = current_time - (self._unknown_alert_cooldown * 10)
            for key in [
                k for k, t in self._unknown_face_alerts.items() if t < stale_before
            ]:
                del self._unknown_face_alerts[key]

            # Create a simple face ID based on position
            face_id = f"{x//50}_{y//50}_{w//50}_{h//50}"

            # Check if we should send alert for this unknown face
            if face_id not in self._unknown_face_alerts:
                # This is a new unknown face - capture and send alert
                logger.warning("[UNKNOWN FACE] Detecting new unknown person")

                # Capture photo of unknown face
                face_roi = frame[y : y + h, x : x + w]
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                random_id = np.random.randint(1000, 9999)
                filename = f"unknown_{timestamp}_{random_id}.jpg"
                filepath = config.UNKNOWN_DIR / filename

                cv2.imwrite(str(filepath), face_roi)
                logger.warning(f"[UNKNOWN_PHOTO] Saved: {filepath}")

                # Send email alert
                try:
                    email_sender.send_unknown_alert(str(filepath))
                    logger.warning("[EMAIL_SENT] Alert sent for unknown face")
                except Exception as e:
                    logger.error(f"[EMAIL_ERROR] Failed to send alert: {e}")

                # Mark that we sent alert for this face
                self._unknown_face_alerts[face_id] = current_time

            # Check cooldown - allow multiple alerts if person stays too long
            elif (
                current_time - self._unknown_face_alerts.get(face_id, 0)
                > self._unknown_alert_cooldown
            ):
                logger.warning(
                    "[UNKNOWN FACE] Same unknown person still present, sending re-alert"
                )

                # Capture photo again
                face_roi = frame[y : y + h, x : x + w]
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                random_id = np.random.randint(1000, 9999)
                filename = f"unknown_{timestamp}_{random_id}.jpg"
                filepath = config.UNKNOWN_DIR / filename

                cv2.imwrite(str(filepath), face_roi)
                logger.warning(f"[UNKNOWN_PHOTO] Re-saved: {filepath}")

                # Send alert again
                try:
                    email_sender.send_unknown_alert(str(filepath))
                    logger.warning("[EMAIL_SENT] Re-alert sent for unknown face")
                except Exception as e:
                    logger.error(f"[EMAIL_ERROR] Failed to send re-alert: {e}")

                self._unknown_face_alerts[face_id] = current_time

        except Exception as e:
            logger.error(f"[UNKNOWN_FACE_ERROR] {e}")

    def _demo_loop(self):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(
            frame,
            "DEMO MODE",
            (200, 180),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2,
        )
        cv2.putText(
            frame,
            f"Mode: {self.mode.upper()}",
            (230, 230),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
        )
        cv2.putText(
            frame,
            datetime.now().strftime("%d %b %Y %H:%M:%S"),
            (200, 270),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (200, 200, 200),
            1,
        )

        self.frame_count += 1
        self._show_frame(frame)
        time.sleep(0.033)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            self.stop_camera()

    def _check_midnight_reset(self):
        today = date.today()
        if today > self._last_reset_date:
            self.marked_today.clear()
            self.last_seen.clear()
            self.last_alert_time.clear()
            self._unknown_face_alerts.clear()
            self._last_reset_date = today
            logger.info("Midnight reset")

    def _show_frame(self, frame):
        cv2.putText(
            frame,
            f"MODE: {self.mode.upper()}",
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
        )
        cv2.putText(
            frame,
            datetime.now().strftime("%d %b %Y %H:%M:%S"),
            (10, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
        )

        with self.face_lock:
            label_count = len(self.label_names)
        cv2.putText(
            frame,
            f"Registered: {label_count} | Marked: {len(self.marked_today)}",
            (10, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (200, 200, 200),
            1,
        )

        try:
            if not self._is_headless and not self._is_demo_mode:
                cv2.imshow("AttendAI", frame)
        except Exception:
            pass

    def get_status(self):
        with self.face_lock:
            registered = len(self.label_names)
        return {
            "running": self.running,
            "mode": self.mode,
            "frames": self.frame_count,
            "registered": registered,
            "marked": len(self.marked_today),
            "headless": self._is_headless,
            "demo_mode": self._is_demo_mode,
            "engine": "haar",
        }


_engine = None
_engine_lock = threading.Lock()


def get_engine():
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = AttendanceEngine()
    return _engine
