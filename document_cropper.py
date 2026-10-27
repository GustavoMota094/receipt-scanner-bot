from pathlib import Path
from typing import List, Optional
import cv2
import numpy as np
from PIL import Image

from schemas import DocumentCorners


def order_coordinates(points: np.ndarray) -> np.ndarray:
    """Orders a 4-point polygon clockwise: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    point_sum = points.sum(axis=1)
    rect[0] = points[np.argmin(point_sum)]
    rect[2] = points[np.argmax(point_sum)]

    point_diff = np.diff(points, axis=1)
    rect[1] = points[np.argmin(point_diff)]
    rect[3] = points[np.argmax(point_diff)]
    return rect


def apply_perspective_transform(image: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Performs perspective rectification with bicubic interpolation to preserve crisp text edges."""
    rect = order_coordinates(points)
    (top_left, top_right, bottom_right, bottom_left) = rect

    width_bottom = np.linalg.norm(bottom_right - bottom_left)
    width_top = np.linalg.norm(top_right - top_left)
    target_width = max(int(width_bottom), int(width_top), 600)

    height_right = np.linalg.norm(top_right - bottom_right)
    height_left = np.linalg.norm(top_left - bottom_left)
    target_height = max(int(height_right), int(height_left), 800)

    destination_points = np.array(
        [
            [0, 0],
            [target_width - 1, 0],
            [target_width - 1, target_height - 1],
            [0, target_height - 1],
        ],
        dtype="float32",
    )

    transform_matrix = cv2.getPerspectiveTransform(rect, destination_points)
    # Using INTER_CUBIC instead of LINEAR prevents blurring printed text
    warped_image = cv2.warpPerspective(
        image,
        transform_matrix,
        (target_width, target_height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return warped_image


def clean_document_background(image: np.ndarray) -> np.ndarray:
    """Removes uneven shadows, ambient color casts (yellowish bulbs), and flattens paper to clean white.

    Applies local background division across individual color channels.
    """
    channels = cv2.split(image)
    normalized_channels = []

    for channel in channels:
        # Morphological dilation bridges printed characters to estimate paper background
        dilated = cv2.dilate(channel, np.ones((7, 7), np.uint8))
        # Median filter creates a smooth continuous lighting surface
        bg_illumination = cv2.medianBlur(dilated, 25)
        bg_illumination = np.maximum(bg_illumination, 1)

        # Background division: (channel / background) * 255
        # Where there is paper (even in deep shadow): channel / bg ~= 1 -> maps to 255 (white)
        # Where there is dark ink: channel / bg < 1 -> remains high-contrast dark
        normalized = np.clip(
            (channel.astype(np.float32) / bg_illumination.astype(np.float32)) * 255.0,
            0,
            255,
        ).astype(np.uint8)
        normalized_channels.append(normalized)

    cleaned_bgr = cv2.merge(normalized_channels)

    # Level adjustment: stretch paper highlights to pure white and punch up black text
    low_cutoff, high_cutoff = 40.0, 235.0
    scale = 255.0 / (high_cutoff - low_cutoff)
    adjusted = np.clip((cleaned_bgr.astype(np.float32) - low_cutoff) * scale, 0, 255).astype(np.uint8)

    # Subtle unsharp masking to restore crisp character boundaries
    blurred = cv2.GaussianBlur(adjusted, (0, 0), 1.5)
    sharpened = cv2.addWeighted(adjusted, 1.25, blurred, -0.25, 0)

    return sharpened


def crop_receipt_with_corners(
    image_path: str,
    ai_corners: Optional[DocumentCorners] = None,
) -> Image.Image:
    """Crops the receipt using AI corners, applies scanner-like background cleaning, and returns a PIL Image."""
    image = cv2.imread(image_path)
    if image is None:
        raise FileNotFoundError(f"Failed to load image from: {image_path}")

    original_height, original_width = image.shape[:2]
    rectified_image = image

    if ai_corners:
        try:
            points = np.array([
                [ai_corners.top_left.x * original_width / 1000.0, ai_corners.top_left.y * original_height / 1000.0],
                [ai_corners.top_right.x * original_width / 1000.0, ai_corners.top_right.y * original_height / 1000.0],
                [ai_corners.bottom_right.x * original_width / 1000.0, ai_corners.bottom_right.y * original_height / 1000.0],
                [ai_corners.bottom_left.x * original_width / 1000.0, ai_corners.bottom_left.y * original_height / 1000.0],
            ], dtype="float32")

            if cv2.contourArea(points) > (original_width * original_height * 0.15):
                print("📐 Applying bicubic perspective rectification...")
                rectified_image = apply_perspective_transform(image, points)
        except Exception as error:
            print(f"⚠️ Failed to apply AI corners: {error}")

    # Apply professional document background normalization
    print("✨ Normalizing paper illumination and sharpening typography...")
    enhanced = clean_document_background(rectified_image)

    final_rgb = cv2.cvtColor(enhanced, cv2.COLOR_BGR2RGB)
    return Image.fromarray(final_rgb)


def build_multipage_pdf(
    image_paths: List[str],
    corners_list: List[Optional[DocumentCorners]],
    output_pdf_path: Path,
) -> None:
    """Processes all captured pages and combines them into a clean multi-page PDF."""
    cropped_pages: List[Image.Image] = []

    for index, (path, corners) in enumerate(zip(image_paths, corners_list), start=1):
        print(f"✂️ Processing page {index}/{len(image_paths)}...")
        cropped = crop_receipt_with_corners(path, corners)
        if cropped.mode in ("RGBA", "P"):
            cropped = cropped.convert("RGB")
        cropped_pages.append(cropped)

    if not cropped_pages:
        raise ValueError("No pages available to generate PDF.")

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    first_page = cropped_pages[0]
    subsequent_pages = cropped_pages[1:]

    first_page.save(
        output_pdf_path,
        "PDF",
        resolution=150.0,
        save_all=True,
        append_images=subsequent_pages,
    )
    print(f"📄 Multi-page PDF successfully saved to: {output_pdf_path}")