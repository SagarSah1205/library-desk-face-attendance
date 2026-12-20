# Library Desk: Face-Recognition Attendance System with AI Study Assistant

A web app that lets library members **sign up with their face, check in and out hands-free**, and track their time in the library, with a **Gemini-powered study helper** for book picks and exam roadmaps. Built with Flask, OpenCV and MySQL, and runs in the browser.

## Screenshots

![Admin dashboard](screenshots/AdminDashboard.png)
![Dashboard](screenshots/Dashboard.png)
![User dashboard](screenshots/UserDashboard.png)
![AI Assistant Study Helper](screenshots/AIAssistantStudyHelper.png)
![Attendance report](screenshots/AttendanceReport.png)
![Admin SignUp](screenshots/SignUp.png)

## Features

**For students**
- Self sign-up: enter a name, capture 30 face samples in the browser, and the model trains automatically
- Face sign-in, with no passwords to remember
- Hands-free check-in and check-out with automatic time-spent calculation
- Personal dashboard: visits, days attended and average stay
- **Study helper** (Google Gemini): top-5 book recommendations with links, and step-by-step preparation roadmaps for exams and goals

**For librarians (admins)**
- Dashboard with live counts: people inside now, visits today, registered readers
- Attendance reports for all readers or a single reader
- Register readers manually, and retrain the recogniser on demand

**Safeguards**
- Duplicate-face detection, so one person can't hold two accounts
- Recognition must match the same person on 3 consecutive frames before anyone is signed in or logged
- Admin accounts can only be created by an existing admin
- Admin passwords are hashed (Werkzeug); secrets are read from environment variables, never stored in code

## Tech stack

| Area | Technology |
|---|---|
| Backend | Python, Flask |
| Face detection and recognition | OpenCV (Haar Cascade + LBPH recognizer) |
| Database | MySQL (PyMySQL) |
| AI | Google Gemini API |
| Frontend | HTML, CSS, JavaScript (`getUserMedia` webcam capture, Fetch API), Jinja2 |
| Deployment | Gunicorn |

## How it works

1. The browser captures webcam frames and sends them to Flask as JPEG images.
2. The server detects the largest face (Haar Cascade), crops it to 200x200 grayscale, and stores it per reader.
3. An LBPH model is trained on all registered faces. At check-in, a new frame is matched against it.
4. A match must pass a distance threshold and repeat on 3 consecutive scans before a visit is recorded.
5. Entry and exit times are stored in MySQL, and the duration is calculated on check-out.

## Database

`library_desk` is created automatically on first run.

| Table | Columns |
|---|---|
| `admins` | `username` (PK), `pw_hash` |
| `visitors` | `id` (PK), `name` |
| `visits` | `id` (PK), `visitor_id` (FK), `visit_date`, `in_time`, `out_time`, `duration` (seconds) |

## Getting started

**Requirements:** Python 3.10+ (3.12 recommended), MySQL Server, a webcam, and Chrome.

```bash
git clone https://github.com/<your-username>/library-desk-face-attendance.git
cd library-desk-face-attendance
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set the environment variables (see `.env.example`):

```bash
set SECRET_KEY=your-long-random-text
set GEMINI_API_KEY=your-gemini-key
set DB_PASSWORD=your-mysql-root-password
# optional: DB_HOST, DB_PORT, DB_USER, DB_NAME, FACE_DEBUG=1
```

On macOS/Linux use `export` instead of `set`. Then start the app:

```bash
python app.py
```

Open **http://127.0.0.1:5000**. Chrome allows camera access only on `localhost` or `https`.

## Usage

1. Open **Sign up**, enter your name and capture your face. Your account is created and you're signed in.
2. Use **Check in** on arrival and **Check out** when leaving.
3. Open **My attendance** to see your visits, or **Study helper** for books and roadmaps.
4. A librarian creates the first admin at `/register`, then signs in to see every reader's reports.

## Project structure

```
library_app/
├── app.py            # Flask routes, MySQL layer, auth
├── face.py           # face detection, training, recognition
├── ai.py             # Gemini integration
├── static/           # style.css, cam.js
├── templates/        # Jinja2 pages
├── requirements.txt
└── .env.example
```

## Deployment

```bash
gunicorn -w 1 -b 0.0.0.0:8000 app:app
```

Host it behind HTTPS (required for the browser camera), such as Render, Railway or nginx on a VPS. Use a single worker, and keep `dataset/` and `trainer.yml` on persistent storage.

## Limitations and future work

- LBPH is lightweight and works offline, but is less accurate than deep-learning recognisers under very different lighting or angles. A next step is to move to embedding-based recognition (ArcFace or `face_recognition`).
- Add liveness detection to block photo spoofing.
- Admin approval step for new sign-ups, and CSV/PDF export of reports.
- Face images are personal data. Store them securely and get consent in any real deployment.

## Author

**Your Name**: Sagar Kumar Sah  [GitHub](https://github.com/SagarSah1205)