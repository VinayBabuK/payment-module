import uuid
from datetime import datetime, timezone
from typing import Optional, List, Tuple
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.models.payment import Payment, PaymentStatus
from app.schemas.payment import PaymentCreate, PaymentStatusUpdate, RefundRequest


class DuplicateIdempotencyKeyError(Exception):
    """Raised when the idempotency_key already exists."""
    def __init__(self, existing: Payment):
        self.existing = existing


class OrderAlreadyPaidError(Exception):
    """Raised when a successful payment already exists for the order."""


class PaymentNotFoundError(Exception):
    pass


class InvalidStatusTransitionError(Exception):
    pass


# Valid status transitions
VALID_TRANSITIONS = {
    PaymentStatus.PENDING: {PaymentStatus.SUCCESS, PaymentStatus.FAILED},
    PaymentStatus.SUCCESS: {PaymentStatus.REFUNDED},
    PaymentStatus.FAILED: set(),
    PaymentStatus.REFUNDED: set(),
}


class PaymentService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_payment(self, data: PaymentCreate) -> Payment:
        """
        Record a new payment.

        Idempotency: if the same idempotency_key arrives again we return the
        existing record unchanged (HTTP 200 with the stored state).

        Duplicate-order guard: we reject a new payment attempt when a
        *successful* payment already exists for that order_id.
        """
        # 1. Idempotency check
        existing = await self._get_by_idempotency_key(data.idempotency_key)
        if existing:
            raise DuplicateIdempotencyKeyError(existing)

        # 2. Duplicate-order guard (successful payment already exists?)
        already_paid = await self._get_successful_payment_for_order(data.order_id)
        if already_paid:
            raise OrderAlreadyPaidError(
                f"Order '{data.order_id}' already has a successful payment "
                f"(payment_id={already_paid.id})."
            )

        payment = Payment(
            id=uuid.uuid4(),
            idempotency_key=data.idempotency_key,
            order_id=data.order_id,
            customer_id=data.customer_id,
            amount=data.amount,
            currency=data.currency,
            status=PaymentStatus.PENDING,
            payment_method=data.payment_method,
            metadata_=data.metadata,
        )
        self.db.add(payment)

        try:
            await self.db.flush()   # surfaces DB-level constraint violations early
        except IntegrityError as exc:
            await self.db.rollback()
            # Race-condition: another request inserted the same idempotency_key
            if "idempotency_key" in str(exc.orig):
                existing = await self._get_by_idempotency_key(data.idempotency_key)
                raise DuplicateIdempotencyKeyError(existing)
            # Race-condition: another request inserted a SUCCESS for this order
            if "uq_order_success" in str(exc.orig):
                raise OrderAlreadyPaidError(
                    f"Order '{data.order_id}' already has a successful payment."
                )
            raise

        await self.db.refresh(payment)
        return payment

    async def update_payment_status(
        self, payment_id: str, data: PaymentStatusUpdate
    ) -> Payment:
        """Update status with transition validation."""
        payment = await self._get_by_id(payment_id)
        if not payment:
            raise PaymentNotFoundError(f"Payment '{payment_id}' not found.")

        allowed = VALID_TRANSITIONS.get(payment.status, set())
        if data.status not in allowed:
            raise InvalidStatusTransitionError(
                f"Cannot transition from '{payment.status}' to '{data.status}'. "
                f"Allowed transitions: {[s.value for s in allowed] or 'none'}."
            )

        # Duplicate-order guard on SUCCESS transition (concurrency safety)
        if data.status == PaymentStatus.SUCCESS:
            already_paid = await self._get_successful_payment_for_order(payment.order_id)
            if already_paid and str(already_paid.id) != str(payment.id):
                raise OrderAlreadyPaidError(
                    f"Order '{payment.order_id}' already has a successful payment."
                )

        payment.status = data.status
        payment.updated_at = datetime.now(timezone.utc)

        if data.gateway_transaction_id:
            payment.gateway_transaction_id = data.gateway_transaction_id
        if data.failure_reason:
            payment.failure_reason = data.failure_reason

        await self.db.flush()
        await self.db.refresh(payment)
        return payment

    async def get_payments_for_order(
        self, order_id: str, page: int = 1, page_size: int = 20
    ) -> Tuple[int, List[Payment]]:
        """Fetch all payments for an order with pagination."""
        offset = (page - 1) * page_size

        count_q = select(func.count()).select_from(Payment).where(Payment.order_id == order_id)
        total = (await self.db.execute(count_q)).scalar_one()

        rows_q = (
            select(Payment)
            .where(Payment.order_id == order_id)
            .order_by(Payment.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        payments = (await self.db.execute(rows_q)).scalars().all()
        return total, list(payments)

    async def refund_payment(self, payment_id: str, data: RefundRequest) -> Payment:
        """Refund a successful payment."""
        payment = await self._get_by_id(payment_id)
        if not payment:
            raise PaymentNotFoundError(f"Payment '{payment_id}' not found.")

        if payment.status != PaymentStatus.SUCCESS:
            raise InvalidStatusTransitionError(
                f"Only SUCCESS payments can be refunded. "
                f"Current status: '{payment.status}'."
            )

        payment.status = PaymentStatus.REFUNDED
        payment.refunded_at = datetime.now(timezone.utc)
        payment.refund_reason = data.refund_reason
        payment.updated_at = datetime.now(timezone.utc)

        await self.db.flush()
        await self.db.refresh(payment)
        return payment

    async def get_payment_by_id(self, payment_id: str) -> Optional[Payment]:
        return await self._get_by_id(payment_id)

    # ── Private helpers ──────────────────────────────────────────────────────

    async def _get_by_id(self, payment_id: str) -> Optional[Payment]:
        try:
            uid = uuid.UUID(payment_id)
        except ValueError:
            return None
        result = await self.db.execute(select(Payment).where(Payment.id == uid))
        return result.scalar_one_or_none()

    async def _get_by_idempotency_key(self, key: str) -> Optional[Payment]:
        result = await self.db.execute(
            select(Payment).where(Payment.idempotency_key == key)
        )
        return result.scalar_one_or_none()

    async def _get_successful_payment_for_order(self, order_id: str) -> Optional[Payment]:
        result = await self.db.execute(
            select(Payment).where(
                Payment.order_id == order_id,
                Payment.status == PaymentStatus.SUCCESS,
            )
        )
        return result.scalar_one_or_none()
