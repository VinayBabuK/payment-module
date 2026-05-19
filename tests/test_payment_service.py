"""
Unit tests for PaymentService business logic using an in-memory SQLite DB.
"""
import pytest
import pytest_asyncio
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base
from app.models.payment import Payment, PaymentStatus, PaymentMethod
from app.schemas.payment import PaymentCreate, PaymentStatusUpdate, RefundRequest
from app.services.payment_service import (
    PaymentService,
    DuplicateIdempotencyKeyError,
    OrderAlreadyPaidError,
    PaymentNotFoundError,
    InvalidStatusTransitionError,
)

# ---------------------------------------------------------------------------
# Test DB setup
# ---------------------------------------------------------------------------

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def engine():
    eng = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture(scope="function")
async def db(engine):
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def service(db):
    return PaymentService(db)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_payload(**kwargs) -> PaymentCreate:
    defaults = dict(
        idempotency_key="idem-001",
        order_id="ORD-001",
        customer_id="CUST-001",
        amount=Decimal("999.00"),
        currency="INR",
        payment_method=PaymentMethod.UPI,
    )
    defaults.update(kwargs)
    return PaymentCreate(**defaults)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_payment_success(service):
    payment = await service.create_payment(make_payload())
    assert payment.status == PaymentStatus.PENDING
    assert payment.order_id == "ORD-001"
    assert payment.idempotency_key == "idem-001"


@pytest.mark.asyncio
async def test_idempotency_returns_existing(service):
    first = await service.create_payment(make_payload())
    with pytest.raises(DuplicateIdempotencyKeyError) as exc_info:
        await service.create_payment(make_payload())
    assert str(exc_info.value.existing.id) == str(first.id)


@pytest.mark.asyncio
async def test_duplicate_order_guard(service):
    # Create first payment and mark it SUCCESS
    p = await service.create_payment(make_payload(idempotency_key="idem-A"))
    await service.update_payment_status(
        str(p.id),
        PaymentStatusUpdate(status=PaymentStatus.SUCCESS, gateway_transaction_id="GW-1"),
    )
    # A second payment attempt for same order should be rejected
    with pytest.raises(OrderAlreadyPaidError):
        await service.create_payment(make_payload(idempotency_key="idem-B"))


@pytest.mark.asyncio
async def test_status_transition_pending_to_success(service):
    p = await service.create_payment(make_payload())
    updated = await service.update_payment_status(
        str(p.id),
        PaymentStatusUpdate(status=PaymentStatus.SUCCESS, gateway_transaction_id="GW-XYZ"),
    )
    assert updated.status == PaymentStatus.SUCCESS
    assert updated.gateway_transaction_id == "GW-XYZ"


@pytest.mark.asyncio
async def test_status_transition_pending_to_failed(service):
    p = await service.create_payment(make_payload())
    updated = await service.update_payment_status(
        str(p.id),
        PaymentStatusUpdate(status=PaymentStatus.FAILED, failure_reason="Insufficient funds"),
    )
    assert updated.status == PaymentStatus.FAILED


@pytest.mark.asyncio
async def test_invalid_transition_failed_to_success(service):
    p = await service.create_payment(make_payload())
    await service.update_payment_status(
        str(p.id), PaymentStatusUpdate(status=PaymentStatus.FAILED, failure_reason="Declined")
    )
    with pytest.raises(InvalidStatusTransitionError):
        await service.update_payment_status(
            str(p.id), PaymentStatusUpdate(status=PaymentStatus.SUCCESS)
        )


@pytest.mark.asyncio
async def test_refund_success(service):
    p = await service.create_payment(make_payload())
    await service.update_payment_status(
        str(p.id),
        PaymentStatusUpdate(status=PaymentStatus.SUCCESS, gateway_transaction_id="GW-R"),
    )
    refunded = await service.refund_payment(str(p.id), RefundRequest(refund_reason="Customer cancelled"))
    assert refunded.status == PaymentStatus.REFUNDED
    assert refunded.refund_reason == "Customer cancelled"
    assert refunded.refunded_at is not None


@pytest.mark.asyncio
async def test_refund_non_success_payment_raises(service):
    p = await service.create_payment(make_payload())
    with pytest.raises(InvalidStatusTransitionError):
        await service.refund_payment(str(p.id), RefundRequest(refund_reason="Test"))


@pytest.mark.asyncio
async def test_get_payments_for_order(service):
    await service.create_payment(make_payload(idempotency_key="A", order_id="ORD-X"))
    await service.create_payment(make_payload(idempotency_key="B", order_id="ORD-X"))
    total, payments = await service.get_payments_for_order("ORD-X")
    assert total == 2
    assert len(payments) == 2


@pytest.mark.asyncio
async def test_get_payments_for_order_empty(service):
    total, payments = await service.get_payments_for_order("NONEXISTENT")
    assert total == 0
    assert payments == []


@pytest.mark.asyncio
async def test_update_nonexistent_payment(service):
    with pytest.raises(PaymentNotFoundError):
        await service.update_payment_status(
            "00000000-0000-0000-0000-000000000000",
            PaymentStatusUpdate(status=PaymentStatus.SUCCESS),
        )
