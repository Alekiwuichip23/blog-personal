from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, UUID7, model_validator
from .block_extensions import BlockType, validate_paragraph

# El PDF muestra dos valores de target/content_type, pero trunca el enumerador completo.
ContentType = Literal["DEV_BLOG", "LANDING_CV", "LANDING_PRODUCT"]
Status = Literal["BORRADOR", "EN_REVISION", "PUBLICADO", "ARCHIVADO"]
Text = Annotated[str, Field(min_length=1)]
Title = Annotated[str, Field(min_length=5)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class MetadataRule(Input):
    field_key: Text
    expected_type: Literal["INT"]
    is_required: StrictBool


class TemplateCreate(Input):
    name: Text
    target_type: ContentType
    is_default: StrictBool
    allow_published_edit: StrictBool
    metadata_contract: list[MetadataRule] = Field(min_length=1)
    layout_structure: dict[str, Any]
    site_id: str = "site-blog"

    @model_validator(mode="after")
    def distinct_metadata(self):
        keys = [rule.field_key for rule in self.metadata_contract]
        if len(keys) != len(set(keys)):
            raise ValueError("metadata_contract contiene field_key repetidos.")
        return self


class TemplateUpdate(Input):
    name: Text
    is_default: StrictBool
    metadata_contract: list[MetadataRule] = Field(min_length=1)
    layout_structure: dict[str, Any]
    # Se aceptan solo para poder emitir el 409 contractual al intentar cambiarlos.
    target_type: ContentType | None = None
    allow_published_edit: StrictBool | None = None
    site_id: str = "site-blog"

    @model_validator(mode="after")
    def distinct_metadata(self):
        keys = [rule.field_key for rule in self.metadata_contract]
        if len(keys) != len(set(keys)):
            raise ValueError("metadata_contract contiene field_key repetidos.")
        return self


class BlockCreate(Input):
    model_config = ConfigDict(json_schema_extra={"allOf": [{"if": {"properties": {"block_type": {"const": "PARAGRAPH"}}}, "then": {"properties": {"content_payload": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}, "additionalProperties": False}}}}], "description": "PARAGRAPH es una extensión local provisional autorizada; no procede del diccionario truncado del PDF."})
    block_type: BlockType
    order_index: Annotated[StrictInt, Field(ge=1)]
    content_payload: dict[str, Any]
    style_config: dict[str, Any] | None = None

    @model_validator(mode="after")
    def paragraph(self):
        if self.block_type == "PARAGRAPH":
            self.content_payload = validate_paragraph(self.content_payload)
        if self.block_type == "RICH_TEXT":
            from .rich_content import sanitize
            if set(self.content_payload) != {"html"} or not isinstance(self.content_payload["html"], str):
                raise ValueError("RICH_TEXT requiere un campo html de texto.")
            self.content_payload = {"html": sanitize(self.content_payload["html"])}
        return self


class BlockEdit(BlockCreate):
    block_id: UUID7 | None = None


class DocumentCreate(Input):
    title: Title
    slug: Slug
    content_type: ContentType
    template_id: UUID7
    metadata_values: dict[str, Any] | None = None
    canvas_blocks: list[BlockCreate] = Field(min_length=1)
    site_id: str = "site-blog"

    @model_validator(mode="after")
    def ordered_blocks(self):
        if [b.order_index for b in self.canvas_blocks] != list(range(1, len(self.canvas_blocks) + 1)):
            raise ValueError("order_index debe ser consecutivo desde 1 y coincidir con el orden de la lista.")
        return self


class DocumentUpdate(Input):
    title: Title
    slug: Slug
    template_id: UUID7 | None = None
    metadata_values: dict[str, Any] | None = None
    canvas_blocks: list[BlockEdit] = Field(min_length=1)
    site_id: str = "site-blog"

    @model_validator(mode="after")
    def ordered_blocks(self):
        if [b.order_index for b in self.canvas_blocks] != list(range(1, len(self.canvas_blocks) + 1)):
            raise ValueError("order_index debe ser consecutivo desde 1 y coincidir con el orden de la lista.")
        return self


class TemplateCreated(BaseModel):
    template_id: UUID7
    name: str
    target_type: ContentType
    is_default: bool
    allow_published_edit: bool
    created_at: str
    site_id: str = "site-blog"


class TemplateView(BaseModel):
    template_id: UUID7
    name: str
    target_type: ContentType
    is_default: bool
    allow_published_edit: bool
    metadata_contract: list[MetadataRule]
    layout_structure: dict[str, Any]
    site_id: str = "site-blog"


class TemplateUpdated(BaseModel):
    template_id: UUID7
    name: str
    is_default: bool
    metadata_contract: list[MetadataRule]
    layout_structure: dict[str, Any]
    site_id: str = "site-blog"


class TemplatePage(BaseModel):
    items: list[TemplateView]
    next_cursor: str | None


class BlockView(BlockCreate):
    block_id: UUID7


class DocumentCreated(BaseModel):
    document_id: UUID7
    status: Status
    slug: str
    template_id: UUID7
    updated_at: str
    site_id: str = "site-blog"


class DocumentView(DocumentCreated):
    title: str
    summary: str | None = None
    content_markdown: str | None = None
    content_type: ContentType
    frozen_template: dict[str, Any] | None = None
    metadata_values: dict[str, Any] | None = None
    canvas_blocks: list[BlockView]
    latest_review: dict[str, Any] | None = None
    published_at: str | None = None


class DocumentPage(BaseModel):
    items: list[DocumentView]
    next_cursor: str | None


class DocumentEdited(BaseModel):
    document_id: UUID7
    status: Status
    updated_at: str
    recompilation_triggered: bool
    job_id: UUID7 | None = None
    site_id: str = "site-blog"


class TemplateDeleted(BaseModel):
    deleted_template_id: UUID7
    reassigned_drafts_count: int
    active_fallback_template_id: UUID7
    site_id: str = "site-blog"


class Archived(BaseModel):
    document_id: UUID7
    status: Literal["ARCHIVADO"]
    updated_at: str
    site_id: str = "site-blog"


class Publish(Input):
    override_review_warnings: StrictBool = False


class Presentation(Input):
    author: Text = "Alessandra Beltrán"
    description: str = ""
    date: str
    categories: list[Text] = Field(default_factory=list)
    image: str = ""
    image_alt: str = ""

    @model_validator(mode="after")
    def editorial_date(self):
        from datetime import date
        from .categories import normalize
        if date.fromisoformat(self.date).isoformat()!=self.date:
            raise ValueError("Usa YYYY-MM-DD.")
        self.categories = normalize(self.categories)
        return self


class ReviewReport(Input):
    report_id: UUID7
    findings: list[dict[str, Any]]
    audited_at: str

    @model_validator(mode="after")
    def timestamp(self):
        from datetime import datetime
        if datetime.fromisoformat(self.audited_at.replace("Z", "+00:00")).tzinfo is None:
            raise ValueError("audited_at requiere zona horaria.")
        return self


class Published(BaseModel):
    document_id: UUID7
    status: Literal["PUBLICADO"]
    frozen_template: dict[str, Any]
    published_at: str
    job_id: UUID7
    compilation: Literal["QUEUED"]
    deployment: Literal["NOT_REQUESTED"]
    site_id: str = "site-blog"


class ReviewSubmitted(BaseModel):
    document_id: UUID7
    status: Literal["EN_REVISION"]
    latest_review: dict[str, Any] | None
    review_request_id: UUID7
    site_id: str = "site-blog"


class SiteCreate(Input):
    name: Text
    slug: Slug
    site_type: ContentType
    domain: str | None = None
    color: str | None = None
    is_active: StrictBool = True


class SiteView(BaseModel):
    id: str
    slug: str
    name: str
    site_type: ContentType
    domain: str | None = None
    color: str | None = None
    is_active: bool = True
    created_at: str


class DashboardSummaryView(BaseModel):
    period: str
    totals: dict[str, Any]
    sites: list[dict[str, Any]]
    ranking: list[dict[str, Any]]
    history: list[dict[str, Any]]
