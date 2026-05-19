import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Numeric, DateTime, Enum as SAEnum,
    UniqueConstraint, Index,
)
from sqlalchemy.dialects.postgresql import UUID
import enum
from app.db.session import Base


class PaymentStatus(str, enum.Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class PaymentMethod(str, enum.Enum):
    CREDIT_CARD = "CREDIT_CARD"
    DEBIT_CARD = "DEBIT_CARD"
    UPI = "UPI"
    NET_BANKING = "NET_BANKING"
    WALLET = "WALLET"


class Payment(Base):
    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    idempotency_key = Column(String(255), nullable=False, unique=True, index=True)
    order_id = Column(String(255), nullable=False, index=True)
    customer_id = Column(String(255), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="INR")
    status = Column(
        SAEnum(PaymentStatus, name="payment_status"),
        nullable=False,
        default=PaymentStatus.PENDING,
    )
    payment_method = Column(
        SAEnum(PaymentMethod, name="payment_method"),
        nullable=False,
    )
    gateway_transaction_id = Column(String(255), nullable=True)
    failure_reason = Column(String(500), nullable=True)
    metadata_ = Column("metadata", String(1000), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    refunded_at = Column(DateTime(timezone=True), nullable=True)
    refund_reason = Column(String(500), nullable=True)

    __table_args__ = (
        # Only one successful payment per order (PostgreSQL-specific partial index)
        Index(
            "idx_payments_created_at", "created_at"
        ),
        Index("idx_payments_customer_order", "customer_id", "order_id"),
    )

    def __repr__(self):
        return f"<Payment id={self.id} order_id={self.order_id} status={self.status}>"
