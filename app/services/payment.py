"""Simulated downstream payment processor."""

from __future__ import annotations

import asyncio
import secrets
from typing import Any

from ..config import get_settings
from ..logger import get_logger


log = get_logger(__name__)


async def process_payment(
    *,
    request_id: str,
    idempotency_key: str,
    amount: float,
    currency: str,
) -> tuple[int, dict[str, Any]]:
    settings = get_settings()
    log.info(
        "payment.start",
        extra={
            "requestId": request_id,
            "idempotencyKey": idempotency_key,
            "amount": amount,
            "currency": currency,
        },
    )

    await asyncio.sleep(settings.payment_simulated_delay_seconds)

    charge_id = f"ch_{secrets.token_hex(8)}"
    response: dict[str, Any] = {
        "message": f"Charged {amount} {currency}",
    }

    log.info(
        "payment.success",
        extra={
            "requestId": request_id,
            "idempotencyKey": idempotency_key,
            "chargeId": charge_id,
        },
    )

    return 200, response
