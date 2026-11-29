# AttendAI

## Installation

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your email credentials, then make
sure `haarcascade_frontalface_default.xml` is present in the project root.

## Quick Start

```bash
# 1. Register people
python register_faces.py

# 2. Train model
python train.py

# 3. Start attendance (CLI) or monitoring
python main.py
python run_monitoring.py

# 4. Or start the web dashboard
python app.py
```

## Features
- Face Registration (LBPH)
- Real-time Recognition
- Email Alerts to Advisor & HOD
- Daily Reports
- SQLite Database
- Web Dashboard with login
- Electron desktop wrapper
