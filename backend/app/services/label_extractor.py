import asyncio
import logging

from google.genai import types
from pydantic import BaseModel

from app.config import settings
from app.services.extractor import ExtractionError, _get_client, _is_busy

log = logging.getLogger("uvicorn.error")


class LabelResult(BaseModel):
    is_medicine_package: bool
    brand_name: str | None = None
    generic_names: list[str]
    strength: str | None = None
    form: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    expiry: str | None = None
    legible: bool
    confidence: float


PROMPT = """You are reading a photo of medicine packaging (a strip, box, bottle or label).
Extract only what is printed.

Rules:
- If the image does not show medicine packaging, set is_medicine_package to false.
- brand_name: the product name as printed. generic_names: the active ingredients listed in the
  composition, names only, without strengths. strength: the strengths exactly as printed
  (for example "500 mg"). Use null for anything not printed.
- batch_number and expiry exactly as printed (for example "EXP 08/2027"). Never infer a date.
- NEVER guess. If text is blurry or cut off, set legible to false and lower the confidence.
- confidence is 0 to 1 for how sure you are of the whole reading.
- Do not describe uses, doses or advice."""


async def _call(model: str, data: bytes, mime_type: str) -> LabelResult:
    response = await _get_client().aio.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=data, mime_type=mime_type), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=LabelResult,
            temperature=0,
        ),
    )
    return LabelResult.model_validate_json(response.text)


async def read_label(data: bytes, mime_type: str) -> LabelResult:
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
                log.exception("Label reading failed on %s", model)
                break

    raise ExtractionError(str(last), busy=bool(last) and _is_busy(last)) from last
