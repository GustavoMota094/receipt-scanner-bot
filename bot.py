import asyncio
import logging
import os
from typing import List, Optional
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

import messages
from config import settings
from document_cropper import build_multipage_pdf
from schemas import DocumentCorners, ReceiptMetadata
from vision_service import extract_page_corners_only, extract_primary_page_data

# Configure structured console logging
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("receipt_bot")


def build_confirmation_keyboard(page_count: int) -> InlineKeyboardMarkup:
    """Builds the interactive keyboard with localized labels."""
    keyboard = [
        [InlineKeyboardButton(messages.format_confirm_button_label(page_count), callback_data="btn_confirm")],
        [
            InlineKeyboardButton(messages.BTN_EDIT_ORDER, callback_data="btn_edit_order"),
            InlineKeyboardButton(messages.BTN_EDIT_DELIVERY, callback_data="btn_edit_delivery"),
            InlineKeyboardButton(messages.BTN_EDIT_CUSTOMER, callback_data="btn_edit_customer"),
        ],
        [InlineKeyboardButton(messages.BTN_CANCEL, callback_data="btn_cancel")],
    ]
    return InlineKeyboardMarkup(keyboard)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the /start command."""
    await update.message.reply_text(messages.WELCOME_TEXT, parse_mode="Markdown")


async def handle_incoming_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles photo ingestion with friendly status updates and sanitized error reporting."""
    message = update.message
    settings.temp_storage_dir.mkdir(parents=True, exist_ok=True)

    if "image_paths" not in context.user_data:
        context.user_data["image_paths"] = []
        context.user_data["corners_list"] = []

    page_index = len(context.user_data["image_paths"]) + 1
    temp_image_path = settings.temp_storage_dir / f"receipt_{message.chat_id}_p{page_index}.jpg"

    try:
        if message.photo:
            telegram_file = await message.photo[-1].get_file()
        elif message.document and message.document.mime_type.startswith("image/"):
            telegram_file = await message.document.get_file()
        else:
            await message.reply_text(messages.ERROR_INVALID_IMAGE)
            return

        status_msg = await message.reply_text(messages.DOWNLOADING_IMAGE)
        await telegram_file.download_to_drive(custom_path=str(temp_image_path))
        context.user_data["image_paths"].append(str(temp_image_path))

        # CASE 1: Primary Page (Metadata + Corners)
        if page_index == 1:
            await status_msg.edit_text(messages.ANALYZING_FIRST_PAGE)

            metadata: ReceiptMetadata = await asyncio.to_thread(
                extract_primary_page_data, str(temp_image_path)
            )

            context.user_data["receipt_metadata"] = metadata
            context.user_data["corners_list"].append(metadata.document_corners)

            summary_text = messages.format_summary_card(
                order=metadata.order_number,
                delivery=metadata.delivery_number,
                customer=metadata.customer_name,
                is_signed=metadata.is_signed,
                page_count=1,
            )

            await status_msg.edit_text(
                summary_text,
                parse_mode="Markdown",
                reply_markup=build_confirmation_keyboard(page_count=1),
            )

        # CASE 2: Subsequent Pages (Corners only)
        else:
            await status_msg.edit_text(messages.ANALYZING_SUBSEQUENT_PAGE.format(page_index=page_index))

            corners: DocumentCorners = await asyncio.to_thread(
                extract_page_corners_only, str(temp_image_path)
            )

            context.user_data["corners_list"].append(corners)
            current_count = len(context.user_data["image_paths"])
            metadata: ReceiptMetadata = context.user_data["receipt_metadata"]

            notice_prefix = messages.format_page_added_notice(current_count)
            summary_text = messages.format_summary_card(
                order=metadata.order_number,
                delivery=metadata.delivery_number,
                customer=metadata.customer_name,
                is_signed=metadata.is_signed,
                page_count=current_count,
            )

            await status_msg.edit_text(
                f"{notice_prefix}{summary_text}",
                parse_mode="Markdown",
                reply_markup=build_confirmation_keyboard(page_count=current_count),
            )

    except Exception as error:
        logger.exception("Failed to process incoming receipt image: %s", error)
        await message.reply_text(messages.ERROR_INGESTION_FAILED)
        if temp_image_path.exists():
            temp_image_path.unlink()


async def handle_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles keyboard interactions with localized status messages."""
    query = update.callback_query
    await query.answer()

    action = query.data
    metadata: Optional[ReceiptMetadata] = context.user_data.get("receipt_metadata")
    image_paths: List[str] = context.user_data.get("image_paths", [])
    corners_list: List[Optional[DocumentCorners]] = context.user_data.get("corners_list", [])

    if not metadata or not image_paths:
        await query.edit_message_text(messages.SESSION_EXPIRED)
        return

    if action == "btn_confirm":
        await query.edit_message_text(messages.PROCESSING_FINAL_PDF)

        total_pages = len(image_paths)
        filename = metadata.format_destination_filename()
        target_path = settings.network_output_dir / filename

        try:
            await asyncio.to_thread(build_multipage_pdf, image_paths, corners_list, target_path)

            success_text = messages.format_success_archived(filename, total_pages)
            await query.edit_message_text(success_text, parse_mode="Markdown")

            with open(target_path, "rb") as pdf_file:
                await query.message.reply_document(
                    document=pdf_file,
                    filename=filename,
                    caption=messages.PDF_CAPTION,
                )

        except Exception as error:
            logger.exception("Failed to build and save final PDF: %s", error)
            await query.edit_message_text(messages.ERROR_ARCHIVING_FAILED)

        finally:
            for path in image_paths:
                if os.path.exists(path):
                    os.remove(path)
            context.user_data.clear()

    elif action == "btn_edit_order":
        context.user_data["awaiting_field"] = "order_number"
        await query.message.reply_text(messages.PROMPT_EDIT_ORDER, parse_mode="Markdown")

    elif action == "btn_edit_delivery":
        context.user_data["awaiting_field"] = "delivery_number"
        await query.message.reply_text(messages.PROMPT_EDIT_DELIVERY, parse_mode="Markdown")

    elif action == "btn_edit_customer":
        context.user_data["awaiting_field"] = "customer_name"
        await query.message.reply_text(messages.PROMPT_EDIT_CUSTOMER, parse_mode="Markdown")

    elif action == "btn_cancel":
        for path in image_paths:
            if os.path.exists(path):
                os.remove(path)
        context.user_data.clear()
        await query.edit_message_text(messages.OPERATION_CANCELLED)


async def handle_text_correction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Updates field corrections and presents the updated summary card."""
    field_to_edit = context.user_data.get("awaiting_field")
    metadata: Optional[ReceiptMetadata] = context.user_data.get("receipt_metadata")
    image_paths = context.user_data.get("image_paths", [])

    if not field_to_edit or not metadata:
        return

    new_value = update.message.text.strip()
    if field_to_edit == "delivery_number":
        new_value = new_value.zfill(3)

    setattr(metadata, field_to_edit, new_value)
    context.user_data["awaiting_field"] = None

    summary_text = messages.format_summary_card(
        order=metadata.order_number,
        delivery=metadata.delivery_number,
        customer=metadata.customer_name,
        is_signed=metadata.is_signed,
        page_count=len(image_paths),
    )

    await update.message.reply_text(
        summary_text,
        parse_mode="Markdown",
        reply_markup=build_confirmation_keyboard(page_count=len(image_paths)),
    )


def main():
    logger.info("Initializing Production Receipt Bot (pt-BR Localized)...")

    request_config = HTTPXRequest(
        connect_timeout=30.0,
        read_timeout=60.0,
        write_timeout=60.0,
        pool_timeout=10.0,
    )

    application = (
        ApplicationBuilder()
        .token(settings.telegram_bot_token)
        .request(request_config)
        .build()
    )

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(
        MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_incoming_receipt)
    )
    application.add_handler(CallbackQueryHandler(handle_button_callback))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_correction)
    )

    logger.info("Bot is active and ready to process delivery receipts.")
    application.run_polling()


if __name__ == "__main__":
    main()