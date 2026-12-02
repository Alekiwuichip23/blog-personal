"""Extensión local autorizada, no extraída del enumerador truncado del profesor."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, StrictStr

BlockType = Literal["HEADING", "CODE", "PARAGRAPH", "RICH_TEXT"]


class Paragraph(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: StrictStr


def validate_paragraph(payload):
    value = Paragraph.model_validate(payload).model_dump()
    value["text"] = value["text"].replace("\r\n", "\n").replace("\r", "\n")
    return value
