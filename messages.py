"""User-facing message templates localized in Brazilian Portuguese (pt-BR)."""

WELCOME_TEXT = (
    "👋 *Olá! Bem-vindo ao assistente de Termos de Entrega.*\n\n"
    "Envie uma foto do termo de recebimento assinado para começar.\n"
    "Se o comprovante tiver mais de uma folha, basta enviar uma após a outra."
)

DOWNLOADING_IMAGE = "📥 Recebendo imagem... Por favor, aguarde."
ANALYZING_FIRST_PAGE = "🤖 Analisando o termo e identificando os dados... Aguarde um instante."
ANALYZING_SUBSEQUENT_PAGE = "🤖 Identificando os cantos da folha {page_index}... Aguarde."


def format_page_added_notice(page_count: int) -> str:
    """Formats notice when an additional page is appended to current session."""
    return f"➕ *Folha {page_count} anexada com sucesso!*\n\n"


def format_summary_card(
    order: str,
    delivery: str,
    customer: str,
    is_signed: bool,
    page_count: int,
) -> str:
    """Formats the inspection card displayed before archiving."""
    signature_status = "✅ Identificada" if is_signed else "⚠️ NÃO IDENTIFICADA (Verifique!)"
    pages_label = f"{page_count} folha" if page_count == 1 else f"{page_count} folhas"
    page_icons = "📄" * min(page_count, 5)

    return (
        "📄 *Conferência do Termo de Entrega*\n\n"
        f"• *Pedido:* `{order}`\n"
        f"• *Entrega:* `{delivery}`\n"
        f"• *Cliente:* `{customer}`\n"
        f"• *Assinatura:* {signature_status}\n"
        f"• *Folhas anexadas:* {pages_label} {page_icons}\n\n"
        "Confira os dados acima antes de arquivar.\n"
        "💡 *Dica:* Se houver mais folhas deste mesmo termo, envie a próxima foto agora."
    )


def format_confirm_button_label(page_count: int) -> str:
    """Formats label for the final confirmation button."""
    suffix = "Folha" if page_count == 1 else "Folhas"
    return f"✅ Confirmar e Salvar ({page_count} {suffix})"


BTN_EDIT_ORDER = "✏️ Pedido"
BTN_EDIT_DELIVERY = "✏️ Entrega"
BTN_EDIT_CUSTOMER = "✏️ Cliente"
BTN_CANCEL = "❌ Descartar"

PROCESSING_FINAL_PDF = "⏳ Recortando e gerando o PDF final... Aguarde alguns instantes."


def format_success_archived(filename: str, page_count: int) -> str:
    """Formats success confirmation after PDF is saved on network drive."""
    suffix = "folha" if page_count == 1 else "folhas"
    return (
        "🎉 *Termo arquivado com sucesso!*\n\n"
        f"• *Total de páginas:* {page_count} {suffix}\n"
        f"📂 *Arquivo:* `{filename}`"
    )


PDF_CAPTION = "Segue o comprovante digitalizado para conferência."

PROMPT_EDIT_ORDER = "✏️ Digite o *Número do Pedido* correto:"
PROMPT_EDIT_DELIVERY = "✏️ Digite o *Número da Entrega* (exemplo: 1 ou 001):"
PROMPT_EDIT_CUSTOMER = "✏️ Digite o *Nome do Cliente*:"

SESSION_EXPIRED = "⚠️ Sessão expirada ou nenhuma imagem encontrada. Por favor, envie a foto do termo novamente."
OPERATION_CANCELLED = "❌ Operação cancelada. Todas as folhas foram descartadas."

# Sanitized, user-friendly error messages
ERROR_INVALID_IMAGE = "❌ Por favor, envie uma foto válida ou imagem de documento."
ERROR_INGESTION_FAILED = (
    "❌ Não conseguimos ler as informações deste comprovante.\n\n"
    "Por favor, verifique se a folha está inteira enquadrada na câmera, com boa iluminação, e envie novamente."
)
ERROR_ARCHIVING_FAILED = (
    "❌ Ocorreu uma instabilidade ao salvar o arquivo final na rede da empresa.\n\n"
    "Por favor, tente clicar em Confirmar novamente em instantes ou avise o suporte interno."
)