import re
from pydantic import BaseModel, Field


class Point2D(BaseModel):
    """Normalized coordinate point ranging from 0 to 1000."""
    x: int = Field(description="X coordinate normalized from 0 to 1000")
    y: int = Field(description="Y coordinate normalized from 0 to 1000")


class DocumentCorners(BaseModel):
    """The four corners of the receipt paper."""
    top_left: Point2D
    top_right: Point2D
    bottom_right: Point2D
    bottom_left: Point2D


class ReceiptMetadata(BaseModel):
    """Full extracted metadata and corner detection for the primary page."""
    order_number: str = Field(description="Digits after 'Pedido de Venda Nº :'")
    customer_name: str = Field(description="Full text after 'Cliente :'")
    delivery_number: str = Field(description="Number with leading zeros after 'Entrega Nº' (e.g. '001')")
    is_signed: bool = Field(description="True if handwritten signature or details exist in reception section")
    document_corners: DocumentCorners

    def format_destination_filename(self) -> str:
        """Formats the output filename: '{order} {Customer Name Title Case} {delivery_int}.pdf'

        Example: '27104 Marcelo Paulo Da Silva 1.pdf'
        """
        clean_order = re.sub(r"\D", "", str(self.order_number)).strip() or "00000"
        clean_customer = re.sub(r'[\\/*?:"<>|]', "", str(self.customer_name)).strip().title()

        try:
            delivery_digits = re.sub(r"\D", "", str(self.delivery_number))
            delivery_int = int(delivery_digits) if delivery_digits else 0
        except ValueError:
            delivery_int = 0

        return f"{clean_order} {clean_customer} {delivery_int}.pdf"


class SubsequentPageData(BaseModel):
    """Schema for secondary pages where only corner detection is required."""
    document_corners: DocumentCorners