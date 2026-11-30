"""
Training Module for AttendAI
Train LBPH Face Recognizer with proper label mapping
"""

import cv2
import numpy as np
import pickle
import config
import database
from logger import get_logger

logger = get_logger()

# Global label map - label_id -> original_name
LABEL_MAP = {}


def _best_match(folder_name, person_map):
    """Find best matching person for a folder name."""
    folder_lower = folder_name.lower()
    matches = []
    
    for safe_name, person_info in person_map.items():
        if safe_name in folder_lower:
            score = len(safe_name)
            matches.append((score, person_info))
    
    if not matches:
        return None
    
    matches.sort(key=lambda x: x[0], reverse=True)
    return matches[0][1]


def _extract_roll_from_folder(folder_name):
    """Extract roll number from folder name."""
    parts = folder_name.replace("_", " ").replace("-", " ").split()
    for part in parts:
        if part.isdigit() and len(part) >= 3:
            return part
    return ""


def _load_image(image_path, target_size):
    """Load and preprocess image. Dataset images are ALREADY extracted faces."""
    try:
        img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None
        if img.shape[0] < 20 or img.shape[1] < 20:
            return None
        
        # Dataset images are ALREADY extracted faces, so just resize directly
        # Do NOT apply cascade detection - it would corrupt the face
        img = cv2.resize(img, target_size)
        
        return img
    except Exception:
        return None


def _augment(img):
    """Generate lighting/shift variants so the model tolerates real-world
    changes between registration and live recognition."""
    h, w = img.shape
    variants = [img]
    variants.append(cv2.convertScaleAbs(img, alpha=1.0, beta=25))
    variants.append(cv2.convertScaleAbs(img, alpha=1.0, beta=-25))
    variants.append(cv2.convertScaleAbs(img, alpha=1.25, beta=0))
    variants.append(cv2.convertScaleAbs(img, alpha=0.75, beta=0))
    for dx, dy in ((4, 3), (-4, -3)):
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        variants.append(cv2.warpAffine(img, M, (w, h),
                                       borderMode=cv2.BORDER_REPLICATE))
    return variants


def train_model():
    """Train the face recognition model."""
    logger.info("Starting model training")
    
    faces = []
    labels = []
    label_names = {}
    
    if not config.DATASET_DIR.exists():
        logger.error("Dataset directory not found")
        return False
    
    user_folders = [f for f in config.DATASET_DIR.iterdir() if f.is_dir()]
    
    if not user_folders:
        logger.error("No registered users found")
        return False
    
    logger.info(f"Found {len(user_folders)} registered users")
    
    people = database.get_active_people()
    person_map = {}
    for p in people:
        person_id = p.get('id')
        name = p.get('name', '')
        role = p.get('role', 'student')
        roll = p.get('roll_number') or ''
        
        if not name:
            continue
        
        safe_name = name.replace(" ", "_").lower()
        person_map[safe_name] = {
            'id': person_id,
            'name': name,
            'role': role.lower(),
            'roll': roll
        }
    
    target_size = tuple(config.ATTENDANCE_CONFIG.get("image_size", (200, 200)))
    threshold = float(config.ATTENDANCE_CONFIG.get("confidence_threshold", 100))
    
    label_id = 0
    total_images = 0
    skipped_images = 0
    
    for user_folder in sorted(user_folders):
        folder_name = user_folder.name
        
        matched_person = _best_match(folder_name, person_map)
        
        if matched_person:
            person_name = matched_person['name']
            role = matched_person['role']
            roll = matched_person['roll']
            person_id = matched_person['id']
            logger.debug(f"Matched folder '{folder_name}' to person ID {person_id}")
        else:
            logger.warning(f"Folder '{folder_name}' not matched to any registered person - skipping")
            continue
        
        display = f"{person_name} ({roll or role})"
        
        image_files = list(user_folder.glob("*.jpg")) + list(user_folder.glob("*.png"))
        
        if not image_files:
            logger.warning(f"No images found for: {display}")
            continue
        
        logger.info(f"Loading {len(image_files)} images for: {display}")
        
        valid_count = 0
        for image_file in image_files:
            img = _load_image(image_file, target_size)
            if img is None:
                skipped_images += 1
                logger.debug(f"Skipped invalid image: {image_file.name}")
                continue
            
            for aug_img in _augment(img):
                faces.append(aug_img)
                labels.append(label_id)
            valid_count += 1
        
        if valid_count > 0:
            label_names[label_id] = display
            total_images += valid_count
            label_id += 1
    
    if not faces:
        logger.error("No valid face images found")
        logger.error(f"Skipped {skipped_images} invalid images across all folders")
        return False
    
    logger.info(f"Training with {total_images} images, {len(label_names)} users")
    
    try:
        recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=1,
            neighbors=8,
            grid_x=8,
            grid_y=8,
            threshold=threshold
        )
        
        faces_array = np.array(faces, dtype='uint8')
        labels_array = np.array(labels, dtype='int32')
        
        recognizer.train(faces_array, labels_array)
        
        config.TRAINER_DIR.mkdir(exist_ok=True)
        recognizer.save(str(config.TRAINER_FILE))
        
        # Save label map
        global LABEL_MAP
        LABEL_MAP = label_names.copy()
        label_map_path = config.TRAINER_DIR / "label_map.pkl"
        with open(label_map_path, 'wb') as f:
            pickle.dump(LABEL_MAP, f)
        
        logger.info("Training completed successfully")
        logger.info(f"Model saved: {config.TRAINER_FILE}")
        logger.info(f"Label map saved: {label_map_path}")
        logger.info(f"Trained {len(label_names)} users:")
        for lid, name in sorted(label_names.items()):
            logger.info(f"  - Label {lid}: {name}")
        
        return True
        
    except Exception as e:
        logger.exception(f"Training failed: {e}")
        return False


def load_label_map():
    """Load label map from file."""
    global LABEL_MAP
    label_map_path = config.TRAINER_DIR / "label_map.pkl"
    if label_map_path.exists():
        try:
            with open(label_map_path, 'rb') as f:
                LABEL_MAP = pickle.load(f)
            logger.info(f"Label map loaded: {LABEL_MAP}")
            return LABEL_MAP
        except Exception as e:
            logger.error(f"Failed to load label map: {e}")
    return {}


if __name__ == "__main__":
    database.init_database()
    success = train_model()
    exit(0 if success else 1)
