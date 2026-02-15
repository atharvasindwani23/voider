"""
VoiceCart Payment Agent
=======================
Handles Fetch.ai Payment Protocol for service fee collection ($1 USDC per order).

This is separate from Visa MCP which handles merchant payments.
- Fetch.ai Payment Protocol = service fee for using VoiceCart agent
- Visa MCP = paying the actual merchant (DoorDash, Instacart, etc.)

Payment Flow:
1. User requests an order
2. Payment Agent sends RequestPayment for $1 USDC service fee
3. User's wallet commits the payment
4. Order proceeds through MCPs
5. Visa MCP pays the merchant
6. Payment Agent completes the service fee transaction
"""

import os
from uuid import uuid4
from datetime import datetime
from typing import Dict, Any

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.payment import (
    Funds,
    RequestPayment,
    CommitPayment,
    RejectPayment,
    CompletePayment,
    CancelPayment,
    payment_protocol_spec,
)

# Configuration
PAYMENT_PORT = int(os.getenv("PAYMENT_PORT", "8005"))
PAYMENT_SEED = os.getenv("PAYMENT_SEED", "voicecart-payment-seed-treehacks-2026")

# Service fee configuration
SERVICE_FEE_AMOUNT = "1.00"  # $1 USDC per order
SERVICE_FEE_CURRENCY = "USDC"
PAYMENT_METHOD = "skyfire"  # or "fet_direct"
PAYMENT_DEADLINE_SECONDS = 300  # 5 minutes to complete payment


# Create the payment agent (acts as seller - collecting service fees)
payment_agent = Agent(
    name="VoiceCart-Payment",
    seed=PAYMENT_SEED,
    port=PAYMENT_PORT,
    endpoint=[f"http://127.0.0.1:{PAYMENT_PORT}/submit"],
)

# Payment protocol with seller role (we're collecting fees)
payment_protocol = Protocol(spec=payment_protocol_spec, role="seller")

# Track pending payments
pending_payments: Dict[str, Dict[str, Any]] = {}


async def request_service_fee(ctx: Context, buyer_address: str, order_details: Dict[str, Any]) -> str:
    """
    Request the $1 USDC service fee from the buyer.
    Returns a reference ID for tracking.
    """
    reference = str(uuid4())
    
    # Store pending payment info
    pending_payments[reference] = {
        "buyer": buyer_address,
        "order": order_details,
        "status": "requested",
        "timestamp": datetime.now().isoformat(),
    }
    
    # Send payment request
    request = RequestPayment(
        accepted_funds=[
            Funds(
                amount=SERVICE_FEE_AMOUNT,
                currency=SERVICE_FEE_CURRENCY,
                payment_method=PAYMENT_METHOD,
            )
        ],
        recipient=ctx.agent.address,
        deadline_seconds=PAYMENT_DEADLINE_SECONDS,
        reference=reference,
        description=f"VoiceCart service fee for order: {order_details.get('item', 'Unknown')}",
        metadata={
            "order_item": order_details.get("item", ""),
            "order_platform": order_details.get("platform", ""),
            "order_price": str(order_details.get("price", 0)),
        }
    )
    
    await ctx.send(buyer_address, request)
    ctx.logger.info(f"Requested ${SERVICE_FEE_AMOUNT} {SERVICE_FEE_CURRENCY} service fee from {buyer_address}")
    
    return reference


@payment_protocol.on_message(CommitPayment)
async def handle_commit(ctx: Context, sender: str, msg: CommitPayment):
    """
    Handle payment commitment from buyer.
    This means the buyer has agreed to pay the service fee.
    """
    ctx.logger.info(f"Received CommitPayment from {sender}: {msg.transaction_id}")
    
    reference = msg.reference
    if reference and reference in pending_payments:
        pending_payments[reference]["status"] = "committed"
        pending_payments[reference]["transaction_id"] = msg.transaction_id
    
    # In a real implementation, we would:
    # 1. Verify the payment on-chain
    # 2. Proceed with the order via MCPs
    # 3. Then complete the payment
    
    # For now, immediately complete the payment
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    
    if reference and reference in pending_payments:
        pending_payments[reference]["status"] = "completed"
    
    ctx.logger.info(f"Completed payment {msg.transaction_id}")


@payment_protocol.on_message(RejectPayment)
async def handle_reject(ctx: Context, sender: str, msg: RejectPayment):
    """
    Handle payment rejection from buyer.
    The order will not proceed.
    """
    ctx.logger.warning(f"Payment rejected by {sender}: {msg.reason}")
    
    # Find and update the pending payment
    for ref, payment in pending_payments.items():
        if payment.get("buyer") == sender and payment.get("status") == "requested":
            payment["status"] = "rejected"
            payment["reject_reason"] = msg.reason
            break


@payment_agent.on_event("startup")
async def on_startup(ctx: Context):
    """Log payment agent startup."""
    ctx.logger.info(f"VoiceCart Payment Agent starting...")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")
    ctx.logger.info(f"Service fee: ${SERVICE_FEE_AMOUNT} {SERVICE_FEE_CURRENCY}")


# Include the payment protocol
payment_agent.include(payment_protocol, publish_manifest=True)


# Export the request function for use by other agents
__all__ = ["payment_agent", "request_service_fee", "pending_payments"]


if __name__ == "__main__":
    payment_agent.run()
