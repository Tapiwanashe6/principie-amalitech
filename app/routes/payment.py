"""Payment processing routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from ..middleware.idempotency import run_idempotent, to_response
from ..schemas import PaymentRequest
from ..services.payment import process_payment


router = APIRouter()


MAX_KEY_LENGTH = 255


@router.post(
    "/process-payment",
    responses={
        200: {"description": "Payment succeeded (may be cached)"},
        400: {"description": "Validation error (missing key, bad JSON, bad body)"},
        409: {"description": "Idempotency-Key reused with a different body"},
        413: {"description": "Request body too large"},
        500: {"description": "Internal server error"},
    },
)
async def process_payment_route(
    request: Request,
    payload: PaymentRequest,
    idempotency_key: str = Header(
        ..., 
        alias="Idempotency-Key",
        description="Unique identifier for the transaction to ensure exactly-once processing.",
        max_length=MAX_KEY_LENGTH,
    ),
) -> JSONResponse:
    key = idempotency_key.strip()

    normalized_body = {"amount": payload.amount, "currency": payload.currency}

    store = request.app.state.store
    request_id = getattr(request.state, "request_id", "-")
    try:
        result = await run_idempotent(
            store=store,
            idempotency_key=key,
            request_id=request_id,
            request_body=normalized_body,
            handler=process_payment,
            handler_kwargs={
                "request_id": request_id,
                "idempotency_key": key,
                "amount": normalized_body["amount"],
                "currency": normalized_body["currency"],
            },
        )
    except HTTPException:
        raise
    return to_response(result)
