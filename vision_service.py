import time
from typing import List
from google import genai
from google.genai import types
from PIL import Image

from config import settings
from schemas import DocumentCorners, ReceiptMetadata, SubsequentPageData

# Initialize official Google GenAI Client
client = genai.Client(api_key=settings.gemini_api_key)

# Models cascade: if the primary model suffers high demand (503), fall back automatically
FALLBACK_MODELS: List[str] = [
    settings.gemini_model,      # Primary: e.g. "gemini-3.8-flash"
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",    # High-throughput fallback
]


def execute_content_generation_with_retry(
    pil_image: Image.Image,
    prompt: str,
    response_schema: type,
    max_retries_per_model: int = 2,
):
    """Executes content generation with exponential backoff and multi-model fallback on 503/429 errors."""
    last_exception = None

    for model_name in FALLBACK_MODELS:
        for attempt in range(1, max_retries_per_model + 1):
            try:
                print(f"🤖 Querying model '{model_name}' (Attempt {attempt}/{max_retries_per_model})...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=[pil_image, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=response_schema,
                        temperature=0.1,
                    ),
                )
                return response

            except Exception as error:
                error_str = str(error)
                last_exception = error

                # Check if error is related to high demand / service overload (503 / 429)
                if "503" in error_str or "429" in error_str or "UNAVAILABLE" in error_str:
                    wait_seconds = attempt * 2.5
                    print(f"⚠️ Model '{model_name}' overloaded (503/429). Retrying in {wait_seconds:.1f}s...")
                    time.sleep(wait_seconds)
                else:
                    # If it is an unrecoverable client-side error (e.g. 400), don't retry blindly
                    raise error

        print(f"⚠️ Switching to fallback model after exhausting retries on '{model_name}'...")

    raise RuntimeError(f"All model endpoints failed. Last error: {last_exception}")


def extract_primary_page_data(image_path: str) -> ReceiptMetadata:
    """Extracts order metadata and document corners from the primary receipt page."""
    pil_image = Image.open(image_path)

    prompt = (
        "Analyze this delivery receipt image carefully. "
        "Extract the required order metadata and accurately locate the 4 corners of the white receipt paper. "
        "The corners must be normalized integer coordinates from 0 to 1000."
    )

    response = execute_content_generation_with_retry(
        pil_image=pil_image,
        prompt=prompt,
        response_schema=ReceiptMetadata,
    )

    if response.parsed:
        return response.parsed
    return ReceiptMetadata.model_validate_json(response.text)


def extract_page_corners_only(image_path: str) -> DocumentCorners:
    """Fast corner-only extraction for subsequent receipt pages."""
    pil_image = Image.open(image_path)

    prompt = (
        "Locate the 4 corners of the white paper receipt in this image. "
        "The coordinates must be normalized integers from 0 to 1000."
    )

    response = execute_content_generation_with_retry(
        pil_image=pil_image,
        prompt=prompt,
        response_schema=SubsequentPageData,
    )

    if response.parsed:
        return response.parsed.document_corners
    return SubsequentPageData.model_validate_json(response.text).document_corners