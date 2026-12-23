# AUSHADHI: Sprint Plan

Personal Medicine Intelligence Platform
Stack: React + Vite + Tailwind (UI from Figma) | FastAPI | MongoDB Atlas | PaddleOCR + OpenCV | Gemini
Final delivery: responsive web app, then Android app via Capacitor

Status key: [x] done | [~] code written, verification pending | [ ] not started

---

## Sprint 0: Project setup [x]
Goal: a working development environment.
- [x] Project folder, Git repo, GitHub backup, root .gitignore
- [x] Frontend: Vite + React + Tailwind + lucide-react + react-router + axios
- [x] Backend: venv, FastAPI, uvicorn, CORS, /health endpoint
- [x] Config via .env (never committed)
Done when: frontend opens on :5173 and /health returns ok on :8000.

## Sprint 1: Foundation and authentication [~]
Goal: users can create an account and log in securely.
- [x] MongoDB Atlas connected (motor), unique email index
- [x] Argon2 password hashing, JWT access tokens (60 min)
- [x] POST /auth/register (with medical-data consent), POST /auth/login, GET /auth/me
- [x] get_current_user dependency to protect routes
- [ ] Verify: register, duplicate email = 409, wrong password = 401, /auth/me with token
- [ ] Postponed to Sprint 8: email verification, password reset, logout/refresh tokens
Done when: all five verify checks pass in /docs.

## Sprint 2: Profiles and family [~]
Goal: every record in the app belongs to a person, and only the owner can see it.
- [x] GET/PATCH /users/me (name, language en/hi/mr, large-text mode)
- [x] family_profiles: create, list, get, update, delete
- [x] Own profile auto-created, cannot be deleted
- [x] get_owned_profile ownership check (reused by every later module)
- [ ] Verify: the 7 test steps, especially the second account getting 404 on first account's profile
Done when: all tests pass, and a second user cannot read or change the first user's profiles.

## Sprint 3: Prescription scanner (core feature)
Goal: upload a prescription, get an editable list of medicines.
Prerequisite: Python 3.12 or 3.13 venv (PaddleOCR does not support 3.14 yet).
- [ ] Secure upload endpoint (JPG/PNG/PDF only, size limit, content-type check, private storage)
- [ ] Image preprocessing with OpenCV (grayscale, deskew, denoise, contrast)
- [ ] OCR text extraction with confidence per line
- [ ] Medicine name extraction + matching against a medicine list
- [ ] Dosage, frequency, duration, date extraction when legible
- [ ] Unclear text flagged for manual confirmation; the system never guesses a medicine or dose
- [ ] Verification screen data: user corrects and confirms, then saves
- [ ] Collections: prescriptions, prescription_medicines
Done when: a printed prescription is l+uploaded, parsed, corrected by the user and saved
under the right family profile; low-confidence items are visibly flagged.

## Sprint 4: Medicine scanner and knowledge centre
Goal: identify a medicine from its package and show reliable information.
- [ ] Medicine database (collection + seed data from a verified source) and search by brand/generic/manufacturer
- [ ] Package scan: Gemini vision reads label text, matched against the database
- [ ] Barcode/QR reading
- [ ] Never confirm identity from an image alone; match several details and show confidence
- [ ] Medicine detail page data: composition, uses, side effects, precautions, storage, sources
- [ ] Favourites, categories
Done when: a photo of a strip or box returns a matched medicine with its detail page.

## Sprint 5: AI medicine assistant
Goal: plain-language answers about the user's own verified medicines.
- [ ] Assistant endpoint using Gemini with retrieval from the medicine database
- [ ] Context from the user's verified prescription
- [ ] Answers cite sources; clear line between education and personal medical advice
- [ ] Never diagnoses, prescribes, changes doses or says to stop a medicine
- [ ] Emergency-symptom detection that tells the user to seek urgent care
- [ ] English, Hindi, Marathi; original text kept beside translations
- [ ] Voice input and text-to-speech
- [ ] ai_conversations stored per profile
Done when: assistant explains a saved prescription in all three languages with sources and safe refusals.

## Sprint 6: Medicine cabinet, planner and reminders
Goal: manage daily medication.
- [ ] Cabinet: add manually, from prescription or from scan; active and completed courses
- [ ] Schedules built only from user-verified prescription instructions
- [ ] Daily calendar; taken / skipped / missed logging
- [ ] Web push notifications and optional email reminders
- [ ] Adherence statistics
Done when: a reminder fires at the scheduled time and the log updates correctly.

## Sprint 7: Safety features and records
Goal: safety checks and history.
- [ ] Interaction checker from validated references, with severity and sources
- [ ] Duplicate active-ingredient detection across brands
- [ ] Never declares a combination "safe"; always advises a pharmacist or doctor
- [ ] Expiry dates, low-stock alerts, disposal guidance
- [ ] Prescription history, search by date, compare versions (changes only, no advice), export
Done when: two brands with the same ingredient are flagged and expiry alerts appear.

## Sprint 8: Reports, security and release
Goal: a finished, deployable product.
- [ ] Adherence/expiry/prescription reports and PDF export
- [ ] Audit logs, rate limiting, upload hardening, restricted Atlas network access
- [ ] Email verification, password reset, account deletion and data export
- [ ] Review of India requirements (DPDP Act, health-data and CDSCO rules) before real patient data
- [ ] Mobile responsiveness and accessibility (large text mode)
- [ ] Deploy: backend on Render, frontend on Vercel
- [ ] Android app with Capacitor (camera, push notifications)
- [ ] Documentation, testing, project presentation
Done when: the app is live, installable on Android, and security checks pass.

---

## Working rules
- Commit and push at the end of every sprint.
- Frontend screens (from Figma) are wired to each sprint's API once that sprint is verified.
- Secrets live only in .env; anything pasted publicly is regenerated.