import asyncio
import logging

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.config import settings

log = logging.getLogger("uvicorn.error")


class ExtractedMedicine(BaseModel):
    name: str
    strength: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None
    legible: bool
    confidence: float


class ExtractionResult(BaseModel):
    is_prescription: bool
    prescription_date: str | None = None
    doctor_name: str | None = None
    medicines: list[ExtractedMedicine]
    notes: str | None = None


class ExtractionError(Exception):
    def __init__(self, message: str, busy: bool = False):
        super().__init__(message)
        self.busy = busy


PROMPT = """You are reading a medical prescription (printed or handwritten) so that
a patient can review it. Extract only what is actually written.

Rules:
- If the image is not a prescription, set is_prescription to false and return no medicines.
- List each prescribed medicine with strength, dosage, frequency, duration and
  instructions exactly as written. Leave a field null if it is not written or not readable.
- NEVER guess or correct a medicine name or dose. If handwriting is unclear, set
  legible to false, give your best reading of the raw text in name, and set a low confidence.
- confidence is 0 to 1 for how sure you are that the entry was read correctly.
- Do not add medicines, advice or diagnoses that are not on the page.
- Dates and the doctor's name only if clearly visible.
- dosage is the amount taken each time (for example "1 tablet", "5 ml"); frequency is how
  often or when (for example "1 Morning, 1 Night", "twice a day"); put food instructions
  such as "Before Food" in instructions. Leave a field null if the page does not say."""

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.gemini_api_key:
            raise ExtractionError("GEMINI_API_KEY is not set")
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _is_busy(exc: Exception) -> bool:
    return isinstance(exc, errors.APIError) and getattr(exc, "code", None) in (429, 500, 503, 504)


async def _call(model: str, data: bytes, mime_type: str) -> ExtractionResult:
    response = await _get_client().aio.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=data, mime_type=mime_type), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtractionResult,
            temperature=0,
        ),
    )
    return ExtractionResult.model_validate_json(response.text)


async def extract_prescription(data: bytes, mime_type: str) -> ExtractionResult:
    models = [settings.gemini_model]
    if settings.gemini_fallback_model and settings.gemini_fallback_model != settings.gemini_model:
        models.append(settings.gemini_fallback_model)

    last: Exception | None = None
    for model in models:
        for attempt in range(3):
            try:
                return await _call(model, data, mime_type)
            except ExtractionError:
                raise
            except Exception as exc:
                last = exc
                if _is_busy(exc):
                    log.warning("Gemini busy on %s (attempt %d), retrying", model, attempt + 1)
                    await asyncio.sleep(2**attempt)
                    continue
                log.exception("Prescription extraction failed on %s", model)
                break

    raise ExtractionError(str(last), busy=bool(last) and _is_busy(last)) from last
