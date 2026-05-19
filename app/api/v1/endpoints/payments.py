from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.payment import (
    PaymentCreate,
    PaymentStatusUpdate,
    PaymentResponse,
    PaymentListResponse,
    RefundRequest,
)
from app.services.payment_service import (
    PaymentService,
    DuplicateIdempotencyKeyError,
    OrderAlreadyPaidError,
    PaymentNotFoundError,
    InvalidStatusTransitionError,
)

router = APIRouter(prefix="/payments", tags=["Payments"])


def _get_service(db: AsyncSession = Depends(get_db)) -> PaymentService:
    return PaymentService(db)


@router.post(
    "/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a payment",
    responses={
        200: {"description": "Duplicate request – returning existing payment"},
        409: {"description": "Order already has a successful payment"},
        422: {"description": "Validation error"},
    },
)
async def create_payment(
    payload: PaymentCreate,
    service: PaymentService = Depends(_get_service),
):
    """
    Initiate a payment for an order.

    * **Idempotency**: re-sending the same `idempotency_key` returns the
      original payment (HTTP 200) without creating a duplicate record.
    * **Duplicate order guard**: rejects new payments when a *successful*
      payment already exists for the given `order_id`.
    """
    try:
        payment = await service.create_payment(payload)
        return PaymentResponse.model_validate(payment)
    except DuplicateIdempotencyKeyError as exc:
        # Return existing record with 200 – idempotent replay
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=200,
            content=PaymentResponse.model_validate(exc.existing).model_dump(mode="json"),
        )
    except OrderAlreadyPaidError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get(
    "/order/{order_id}",
    response_model=PaymentListResponse,
    summary="Fetch all payments for an order",
)
async def get_payments_for_order(
    order_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: PaymentService = Depends(_get_service),
):
    """Return a paginated list of payments associated with an order."""
    total, payments = await service.get_payments_for_order(order_id, page, page_size)
    return PaymentListResponse(
        total=total,
        payments=[PaymentResponse.model_validate(p) for p in payments],
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    summary="Fetch a single payment",
)
async def get_payment(
    payment_id: str,
    service: PaymentService = Depends(_get_service),
):
    payment = await service.get_payment_by_id(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail=f"Payment '{payment_id}' not found.")
    return PaymentResponse.model_validate(payment)


@router.patch(
    "/{payment_id}/status",
    response_model=PaymentResponse,
    summary="Update payment status",
    responses={
        404: {"description": "Payment not found"},
        409: {"description": "Invalid status transition"},
    },
)
async def update_payment_status(
    payment_id: str,
    payload: PaymentStatusUpdate,
    service: PaymentService = Depends(_get_service),
):
    """
    Update the status of a payment.

    Allowed transitions:
    * `PENDING` → `SUCCESS` | `FAILED`
    * `SUCCESS` → `REFUNDED`
    * `FAILED`  → *(terminal, no further transitions)*
    * `REFUNDED`→ *(terminal, no further transitions)*
    """
    try:
        payment = await service.update_payment_status(payment_id, payload)
        return PaymentResponse.model_validate(payment)
    except PaymentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (InvalidStatusTransitionError, OrderAlreadyPaidError) as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post(
    "/{payment_id}/refund",
    response_model=PaymentResponse,
    summary="(Bonus) Refund a successful payment",
    responses={
        404: {"description": "Payment not found"},
        409: {"description": "Payment is not in SUCCESS state"},
    },
)
async def refund_payment(
    payment_id: str,
    payload: RefundRequest,
    service: PaymentService = Depends(_get_service),
):
    """
    Mark a *successful* payment as **REFUNDED**.

    Only payments in `SUCCESS` status are eligible for refund.
    """
    try:
        payment = await service.refund_payment(payment_id, payload)
        return PaymentResponse.model_validate(payment)
    except PaymentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
