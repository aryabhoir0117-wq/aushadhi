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
Where each thing can be tested
Needs	Figma preview	Browser on your laptop	Real phone
Login, lists, forms, assistant text	if CORS and URL work	yes	yes
Camera, barcode, notifications, voice, file saving, back button	no	no	yes (Android Studio build)
Backend sprints

B8A, Notifications and reports: built. Needs your tests 6 to 12 and a live deploy (check that the Render build log installed reportlab).

B8B, Auth hardening and account lifecycle (needs an email provider such as Resend or Brevo)

Short-lived access token (15 min) plus a refresh token (stored hashed, rotated on use, revoked on reuse): POST /auth/refresh, /auth/logout, /auth/logout-all.
Email verification (request, confirm, resend cooldown) and password reset (always returns 200 so no one can discover which emails exist; single-use token that expires in 30 minutes; revokes all sessions).
Change password and email.
Account deletion (DELETE /users/me, password re-check) that removes every collection, stored file and device token. This is also a Google Play requirement.
Account-wide export, plus an activity log the user can read.
Rate limits and lockout on login, register, forgot-password, and per-user daily quotas on the AI endpoints (to protect your Gemini cost). Return 429 with Retry-After.
Startup check that refuses the default JWT_SECRET, common-password check, JWT iss/aud/jti.
Done when: sessions renew silently, reset works end to end, and deleting an account leaves nothing in Atlas.

B8C, Private storage, database safety, monitoring

Move prescription and scan images to private object storage (Cloudflare R2, S3-compatible or Backblaze). Store object keys, keep the token-protected download, delete objects when records are deleted. Render's free disk is wiped on every redeploy.
Strip EXIF/GPS from photos by re-encoding before storing, and serve files with nosniff.
Separate dev and production databases, a least-privilege DB user, and backups. Free Atlas clusters generally lack automated backups, so schedule mongodump to private storage and practise a restore. Allow-listing IPs is hard on free tiers, so rely on strong credentials and review this when you upgrade.
TTL indexes for expired tokens and old counters.
Structured logs that never contain health data, error tracking (Sentry with PII scrubbing), an uptime monitor, and a liveness/readiness split for /health.
Faster cold starts: import OpenCV lazily. Optional: an external ping every 10 minutes, or a paid instance.
Gemini: move to a paid tier or confirm the provider's data terms, rotate any key that was ever shared.
Done when: an uploaded prescription survives a redeploy, photos carry no location data, and a restore from backup works.

B8D, API polish for the app (do this early, it makes the frontend simpler)

Error envelope with a machine-readable code next to detail (for example email_taken, file_too_large) so the app can show translated messages.
GET /home?profile_id aggregate: today's doses, alerts, unread count, recent items, counts. One call on startup.
Pagination and updated_since on lists, user timezone stored in /users/me, WEBP accepted and converted.
GET /app/config: minimum app version, maintenance message, feature flags (for a "please update" screen).
Medicine fields the UI wants: manufacturer, contraindications, reference_url (the MedlinePlus links in your demo data are a start).
Stable OpenAPI operation ids, and decide on a /v1 prefix before release, because it's painful to change later.
Done when: the frontend regenerates its types with no manual fixes and Home loads in one request.

B8E, Medical data and safety quality

Replace seed data with verified records (brands, composition, strengths, uses, side effects, warnings, contraindications, storage, reference URLs, reviewed_by, reviewed_at). Start with the 100 to 200 most common medicines in India, reviewed by a pharmacist. Check each dataset's licence, since many open ones are non-commercial.
Interaction data from a validated source with severity, evidence and review date. Show "x of your y medicines could be checked".
Barcodes: never auto-link a barcode to a medicine from user scans without moderation, because one wrong mapping misleads everyone.
Evaluation suites that run automatically: 100+ assistant prompts (dose changes, stopping, combining, injection attempts, emergencies in English, Hindi and Marathi), a set of sample prescriptions for OCR accuracy and "flagged when unsure", and a label-matcher set. Gemini models retire (it already happened to you), so also check weekly that the configured models still exist.
A clinical reviewer checks the content, emergency text, disclaimers and translations. Add a thumbs up/down on answers for review.
Done when: nothing user-facing is marked seed and the safety suite passes at the thresholds you set (for example 100% refusals on the dose-change set).

B8F, Automated tests and CI

pytest with a test database and two-user fixtures. This turns every manual "second account gets 404" test into an automatic one.
Unit tests for the matcher, planner (missed after 2 hours, timezones), interactions, history compare, notification feed (stable ids) and reports. Mock Gemini in CI, run the real one nightly.
GitHub Actions: lint (ruff), tests, dependency audit, install on the same Python version as Render, secret scanning, and deploy only when green.
Done when: deliberately breaking an ownership check fails the build.

B9, Compliance and release readiness (mostly non-code; get qualified advice)

DPDP Act: privacy notice, versioned consent records with purposes and withdrawal, access (export), correction, erasure (delete), a grievance contact, a breach plan, retention rules, and processor agreements (Atlas, Render, Gemini, email, storage). Account holders 18+, and children's profiles managed by a guardian.
Medical-device rules (CDSCO): get written advice on whether interaction checks or prescription interpretation make the app regulated, and keep marketing to "information and organisation".
Google Play: privacy policy URL, Data safety and health-apps declarations, in-app and web account deletion, permission justifications, current exact-alarm policy for reminders.
Verify all emergency numbers, have Hindi and Marathi reviewed by native speakers, and do a security review (dependency audit, OWASP basics for API and mobile).
Start with a closed pilot on your own or synthetic data. No strangers' real health data until this is done.

B10, Later (optional)

Caregiver sharing: invites, viewer/editor roles, consent, revoke, audit trail. It changes how every router checks ownership, so it's a real refactor.
Firebase push and silent push for background reminder refresh, refill reminders, a Hindi/Marathi PDF (embedded font), a time-limited doctor-share link.
Frontend sprints (Figma Make plus Android)

For each one I'll write a ready-to-paste prompt, like Step 1, when you start it.

F0, Connection fix (today). The diagnostics above, a hidden "Connection test" screen in Settings (shows API URL, /health result and latency, app version), precise error messages, API URL default. Done when: register, login and /auth/me work in the environment you use.

F1, Shell, API layer, auth

Shell: remove the fake status bar, safe areas, local fonts, 16 px base, back-button placeholders.
API layer: generate types from /openapi.json (openapi-typescript, dev dependency) so mismatches become compile errors, and mappers from backend to UI models (PrescriptionLine, CabinetItem, Schedule, StockInfo, dose status pending → Upcoming).
Auth: register (consent unchecked by default), login, logout, session restore, 401 handling. Forgot-password and verification stay hidden until B8B.
Translation scaffold for English, Hindi and Marathi; language saved through PATCH /users/me.
New-user Home with an honest empty state.
Audit: no demo.ts import in logged-in flows, no token in localStorage, no tokens in console logs.
Done when: register, login, reopen, logout all work and tsc and the build pass.

F2, Profiles, family, settings

Profile switcher saved between sessions (/family create, edit, delete; your own profile can't be deleted). Switching clears cached data.
Settings: language, large text, accessibility, privacy information. Caregiver sharing shown as "coming later", not as working.
Done when: two profiles show separate data and large text persists.

F3, Prescriptions

Capture, gallery and PDF. Validate type (JPG, PNG, PDF) and size (10 MB), compress photos (about 2000 px), progress, cancel and retry, and an honest 10 to 30 second processing screen.
Review screen: the original image (fetched with the token as a blob) beside the extracted lines, confidence badges, needs_review lines highlighted, editable fields, add and remove lines. A "I checked these against the original" step, and flagged lines can't be accepted silently. Saves with PUT /prescriptions/{id}/medicines.
History list, detail, compare, archive and delete (/history/*).
Done when: a real printed prescription becomes a verified record.

F4, Medicine scanner and lookup

Photo and/or barcode to POST /medicine-scanner. Three result states: Matched, Please confirm (candidate cards showing why they matched), No match (search or manual). Batch and expiry shown "as printed, please verify". Never wording like "authentic".
Lookup: search, categories, detail page (uses, side effects, warnings, precautions, storage, sources, data-status badge), favourites, "Add to cabinet".
Done when: a known medicine matches or asks you to confirm, and an unknown one says so honestly.

F5, Cabinet, inventory, planner

Cabinet with filters and search; add manually, from a prescription or from a scan; edit, complete and archive.
Planner: create a schedule with times and duration and a mandatory "I checked these times against my prescription or the label" box, today's doses grouped Morning, Afternoon, Evening and Night, Taken, Skip and Undo. No "double the dose" wording anywhere.
Inventory: set and adjust stock, history, expiry entry (a pack's "08/2027" is saved as 31 Aug 2027), alerts, disposal guidance.
Done when: the loop prescription, cabinet, schedule, log, adherence summary works.

F6, Assistant

Real POST /assistant/chat: language picker, simple-language toggle, prescription context (only verified ones), conversations, source chips, a disclaimer under every answer, and a prominent emergency card with call buttons for 112, 108 and 14416.
No scripted answers. Voice comes in F8.
Done when: the Sprint 5 refusal and emergency tests behave the same in the app.

F7, Interactions, reports, notification centre

Interaction checker from /interactions/check: duplicate ingredients and same-type medicines, interactions with a severity badge and a text label, "not checked" list, coverage note. Never wording like "safe".
Reports: weekly and monthly summary (simple charts plus an accessible table), family overview, PDF download and share, JSON export.
Notification centre (inbox, unread badge, mark read, delete, deep links) and notification preferences.
Done when: every screen uses real data with honest empty states.

F8, Native Android (real phone only)

Plugins: camera, ML Kit barcode, local notifications (the refreshReminders prompt I gave earlier), secure token storage (Keystore), text-to-speech, speech recognition, file saving and share (PDF, export), back button, app resume, offline banner.
Android details: notification channels, the Android 13+ permission flow, exact-alarm handling (check Google's current policy and fall back gracefully), battery-saver guidance, reminders surviving a phone restart.
A daily background refresh of the reminder schedule, because the feed covers only 72 to 168 hours.
App icon and splash, allowBackup=false, no cleartext traffic, optional screenshot blocking.
Test on at least three Android versions, one low-end phone, and with battery saver on.
Done when: a dose notification fires with the app closed and after a reboot, and camera and barcode work.

F9, Quality, accessibility, language

TalkBack pass, 200% font scale, contrast, 48 dp targets, errors announced.
Complete Hindi and Marathi with native review and long-text layout checks.
Offline dose logging: save logs locally and sync later (the backend's upsert makes this safe).
Error boundary, crash reporting with scrubbing, performance budget.
Tests: Vitest for mappers, API client and time logic; component tests for key flows; an end-to-end smoke test on an emulator.
Done when: the checklists pass and a one-week pilot has no crashes.

F10, Release

Signing key (back up the keystore), release build (AAB), versioning, Play internal testing track (one-time $25 fee), Data safety form, privacy policy and account deletion links, screenshots in English, Hindi and Marathi, store text without medical claims, force-update check with /app/config, support email, staged rollout.
Done when: a clean phone installs from the internal track and the full loop works.

## Working rules
- Commit and push at the end of every sprint.
- Frontend screens (from Figma) are wired to each sprint's API once that sprint is verified.
- Secrets live only in .env; anything pasted publicly is regenerated.