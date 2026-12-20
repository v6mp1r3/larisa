from typing import Any, Literal
from pydantic import BaseModel, Field


class TextMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    voice: str | None = Field(default=None, max_length=32)


class TranscriptEditRequest(BaseModel):
    edited_text: str = Field(..., min_length=1, max_length=2000)


class OperatorLoginRequest(BaseModel):
    pin: str | None = Field(default=None, min_length=1, max_length=64)
    email: str | None = Field(default=None, min_length=3, max_length=160)
    password: str | None = Field(default=None, min_length=1, max_length=128)


class OperatorReplyRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class CreateSessionRequest(BaseModel):
    customer_alias: str | None = Field(default=None, max_length=80)


class ConversationSummaryOut(BaseModel):
    headline: str
    department: str
    department_name: str
    risk_level: Literal["high", "medium", "normal"]
    status_note: str
    topics_discussed: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    extracted_facts: list[str] = Field(default_factory=list)
    recommended_action: str
    turn_count: int
    updated_at: str


class MessageOut(BaseModel):
    id: str
    session_id: str
    sender: Literal["customer", "ai_agent", "operator"]
    input_type: Literal["voice", "text"]
    raw_text: str
    normalized_text: str | None = None
    edited_text: str | None = None
    department: str | None = None
    probability: float | None = None
    all_scores: dict[str, float] | None = None
    action: Literal["auto", "human", "clarify"] | None = None  # clarify: Larisa asked a question
    stt_ms: int | None = None
    route_ms: int | None = None
    created_at: str


class SessionOut(BaseModel):
    id: str
    customer_alias: str
    status: Literal["active", "escalated", "resolved"]
    control_mode: Literal["ai", "human"]
    department: str | None = None
    fraud_flag: bool
    live_resume: str
    conversation_summary: ConversationSummaryOut | None = None
    is_seeded: bool
    topic: str | None = None
    has_account: bool = False
    created_at: str
    updated_at: str


class ChatListItemOut(BaseModel):
    """One line of a chat list: the customer's own history, or the operators' history tab."""

    id: str
    customer_alias: str
    status: Literal["active", "escalated", "resolved"]
    control_mode: Literal["ai", "human"]
    department: str | None = None
    fraud_flag: bool
    is_seeded: bool
    topic: str | None = None
    has_account: bool = False
    message_count: int = 0
    preview: str = ""
    created_at: str
    updated_at: str


class SessionDetailOut(SessionOut):
    messages: list[MessageOut] = Field(default_factory=list)


class TurnResponse(BaseModel):
    customer_message: MessageOut
    ai_message: MessageOut | None = None
    session: SessionOut
    spoken_text_en: str | None = None
    login_required: bool = False
    banking_hint: Literal["card_open", "credit_open", "credit_close", "deposit_open", "payment", "bill", "exchange"] | None = None
    quick_replies: list[str] = Field(default_factory=list)  # buttons under Larisa's reply
    sms: str | None = None  # a confirmation code Larisa just sent to the customer's phone. Shown, never saved.


class CustomerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=8, max_length=128)


class CustomerLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class CustomerOut(BaseModel):
    id: str
    name: str
    email: str


class AuditEventOut(BaseModel):
    id: str
    session_id: str
    actor: str
    event_type: str
    details: dict[str, Any]
    created_at: str


class HealthOut(BaseModel):
    status: str
    offline_only: bool
    adapters: dict[str, str]
    db_path: str
