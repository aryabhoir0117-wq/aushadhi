# Aushadhi

**Your personal medicine intelligence platform: scan, understand, organize.**

Aushadhi helps people make sense of their prescriptions and medicines. It reads printed and
handwritten prescriptions, identifies medicines from their packaging, shows reliable medicine
information in simple language, and (in progress) helps families manage medication routines.

> Aushadhi is a student project. It does not diagnose, prescribe, or give personal medical advice,
> and it is not a medical device. Always follow your doctor's and pharmacist's instructions.

## Status

| Sprint | Feature | Status |
|---|---|---|
| 0 | Project setup | Done |
| 1 | Authentication (register, login, JWT) | Done |
| 2 | Profiles and family members | Done |
| 3 | Prescription upload, AI reading, user verification | Done |
| 4 | Medicine database, search, package scanner | In testing |
| 5 | AI medicine assistant (English, Hindi, Marathi, voice) | Planned |
| 6 | Medicine cabinet, planner, reminders | Planned |
| 7 | Interaction checker, duplicate ingredients, expiry and stock, history | Planned |
| 8 | Reports, security hardening, deployment, Android app (Capacitor) | Planned |

## Features

**Working now**
- Secure accounts (Argon2 password hashing, JWT tokens) with explicit consent for processing medical records
- Family profiles, with every record tied to its owner and hidden from other users
- Prescription scanner: upload JPG, PNG or PDF, image cleanup with OpenCV, medicine extraction with
  Gemini vision, per-line confidence, unclear text flagged for manual review, user verification
- Medicine database with detail pages (uses, side effects, warnings, precautions, storage, sources),
  search by brand, generic name or category, and favourites
- Medicine package scanner: reads the label, then matches it using brand, composition, strength and
  barcode together. It shows candidates for the user to confirm when unsure and never guesses

**Planned**: AI assistant, medicine cabinet, reminders, interaction checker, expiry tracking, reports

## Safety principles

- The AI reads text; it does not decide. Unclear handwriting or labels are flagged for the user.
- Medicine information shown to users comes from the database, not from AI-generated text.
- A medicine is never identified from an image alone; several signals must agree.
- No automatic diagnosis, prescribing, dose changes, or advice to stop a medicine.
- Prescription files are private and only accessible to their owner.
- The medicine data currently included is **development seed data** and must be verified against
  official sources before any real use.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite, Tailwind CSS, Lucide icons (UI designed in Figma) |
| Backend | FastAPI (Python), Pydantic |
| Database | MongoDB Atlas (Motor async driver) |
| AI | Google Gemini (vision and language) |
| Image processing | OpenCV |
| Auth | JWT + Argon2 |
| Planned | Capacitor (Android app), Web Push, Render and Vercel deployment |

## Project structure

```
aushadhi/
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app and router registration
│   │   ├── config.py           # Settings from .env
│   │   ├── db.py               # MongoDB connection and indexes
│   │   ├── deps.py             # Auth and ownership dependencies
│   │   ├── security.py         # Password hashing, JWT
│   │   ├── schemas.py          # Auth, profile, prescription models
│   │   ├── schemas_medicine.py # Medicine and scanner models
│   │   ├── seed.py             # Loads seed medicines into MongoDB
│   │   ├── seed_data.py        # Development medicine data
│   │   ├── routers/            # auth, users, family, prescriptions, medicines, medicine_scanner
│   │   └── services/           # preprocess, extractor, label_extractor, matcher
│   ├── requirements.txt
│   └── .env.example
├── frontend/                   # React + Vite app
└── sprint.md                   # Sprint plan
```

## Getting started

**Requirements:** Python 3.12 or newer, Node.js 20 or newer, a free MongoDB Atlas cluster,
and a Gemini API key from Google AI Studio.

### Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\Activate.ps1          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # macOS/Linux: cp .env.example .env
```

Edit `.env` and fill in your values (never commit this file), then:

```powershell
python -m app.seed                 # loads the sample medicines
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API. Use **Authorize** with the token
returned by `POST /auth/login`.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Opens at http://localhost:5173.

### Environment variables

| Variable | Purpose |
|---|---|
| `MONGODB_URI` | MongoDB Atlas connection string |
| `MONGODB_DB` | Database name (default `aushadhi`) |
| `JWT_SECRET` | Long random string for signing tokens |
| `FRONTEND_ORIGIN` | Allowed frontend URL for CORS |
| `GEMINI_API_KEY` | Google AI Studio key |
| `GEMINI_MODEL` | Main Gemini model |
| `GEMINI_FALLBACK_MODEL` | Used if the main model is busy |

## API overview

| Router | Endpoints |
|---|---|
| `/auth` | `POST /register`, `POST /login`, `GET /me` |
| `/users` | `GET /me`, `PATCH /me` |
| `/family` | list, create, get, update, delete family profiles |
| `/prescriptions` | upload and read, list, get, view original file, verify medicines, delete |
| `/medicines` | search, categories, details, favourites |
| `/medicine-scanner` | scan (photo and/or barcode), confirm match, list, get, delete |

## Roadmap

See [sprint.md](sprint.md) for the full plan. Before handling real patient data, the project needs a
review of India's DPDP Act, health-data obligations and CDSCO rules, plus a verified medicine dataset.

## License

To be decided.