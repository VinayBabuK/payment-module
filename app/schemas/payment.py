from uuid import UUID
from decimal import Decimal
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator
from app.models.payment import PaymentStatus, PaymentMethod


# ── Request Schemas ─────────────────────────────────────────────────────────

class PaymentCreate(BaseModel):
    idempotency_key: str = Field(..., min_length=1, max_length=255, description="Unique key to prevent duplicate payments")
    order_id: str = Field(..., min_length=1, max_length=255)
    customer_id: str = Field(..., min_length=1, max_length=255)
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    payment_method: PaymentMethod
    metadata: Optional[str] = Field(None, max_length=1000)

    @field_validator("currency")
    @classmethod
    def currency_uppercase(cls, v: str) -> str:
        return v.upper()

    @field_validator("amount")
    @classmethod
    def amount_precision(cls, v: Decimal) -> Decimal:
        if v != round(v, 2):
            raise ValueError("Amount must have at most 2 decimal places")
        return v

    model_config = {"json_schema_extra": {
        "example": {
            "idempotency_key": "order-123-attempt-1",
            "order_id": "ORD-2026-001",
            "customer_id": "CUST-001",
            "amount": 1999.99,
            "currency": "INR",
            "payment_method": "UPI",
        }
    }}


class PaymentStatusUpdate(BaseModel):
    status: PaymentStatus
    gateway_transaction_id: Optional[str] = Field(None, max_length=255)
    failure_reason: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def validate_failure_reason(self):
        if self.status == PaymentStatus.FAILED and not self.failure_reason:
            raise ValueError("failure_reason is required when status is FAILED")
        return self

    model_config = {"json_schema_extra": {
        "example": {
            "status": "SUCCESS",
            "gateway_transaction_id": "GW-TXN-987654",
        }
    }}


class RefundRequest(BaseModel):
    refund_reason: str = Field(..., min_length=1, max_length=500)

    model_config = {"json_schema_extra": {
        "example": {"refund_reason": "Customer requested cancellation"}
    }}


# ── Response Schemas ─────────────────────────────────────────────────────────

class PaymentResponse(BaseModel):
    id: UUID
    idempotency_key: str
    order_id: str
    customer_id: str
    amount: Decimal
    currency: str
    status: PaymentStatus
    payment_method: PaymentMethod
    gateway_transaction_id: Optional[str]
    failure_reason: Optional[str]
    metadata: Optional[str] = Field(None, alias="metadata_")
    created_at: datetime
    updated_at: datetime
    refunded_at: Optional[datetime]
    refund_reason: Optional[str]

    model_config = {"from_attributes": True, "populate_by_name": True}


class PaymentListResponse(BaseModel):
    total: int
    payments: List[PaymentResponse]


class ErrorResponse(BaseModel):
    detail: str
    code: Optional[str] = None
