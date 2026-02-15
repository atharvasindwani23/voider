"""
VoiceCart Orchestrator Agent
============================
Coordinates the multi-agent workflow for voice commerce.

Workflow:
1. Receive request from Gateway
2. Route to Search Agent for product discovery
3. Route to Compare Agent for price comparison
4. Route to Payment Agent for service fee collection
5. Return consolidated response to Gateway
"""

import os
from datetime import datetime
from typing import Optional, List
from uuid import uuid4

from uagents import Agent, Context, Protocol, Model
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

# Configuration
ORCHESTRATOR_PORT = int(os.getenv("ORCHESTRATOR_PORT", "8002"))
ORCHESTRATOR_SEED = os.getenv("ORCHESTRATOR_SEED", "voicecart-orchestrator-seed-treehacks-2026")


# Internal message models for agent-to-agent communication
class SearchRequest(Model):
    """Request to search for products."""
    query: str
    location: Optional[str] = None
    max_results: int = 5


class SearchResult(Model):
    """Search results from the search agent."""
    products: List[dict]
    source: str
    timestamp: str


class CompareRequest(Model):
    """Request to compare prices across platforms."""
    product_name: str
    products: List[dict]


class CompareResult(Model):
    """Comparison results with best deal."""
    best_deal: dict
    all_options: List[dict]
    savings: float


class OrderRequest(Model):
    """Request to place an order."""
    product: dict
    platform: str
    user_id: str


class OrderResult(Model):
    """Order confirmation."""
    order_id: str
    total: float
    eta: str
    status: str


# Create the orchestrator agent
orchestrator_agent = Agent(
    name="VoiceCart-Orchestrator",
    seed=ORCHESTRATOR_SEED,
    port=ORCHESTRATOR_PORT,
    endpoint=[f"http://127.0.0.1:{ORCHESTRATOR_PORT}/submit"],
)

# Internal protocol for agent communication
internal_protocol = Protocol(name="VoiceCartInternal", version="0.1.0")


@orchestrator_agent.on_event("startup")
async def on_startup(ctx: Context):
    """Log orchestrator startup."""
    ctx.logger.info(f"VoiceCart Orchestrator starting...")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")


@internal_protocol.on_message(SearchRequest)
async def handle_search_request(ctx: Context, sender: str, msg: SearchRequest):
    """
    Handle search requests from the gateway.
    In production, this would route to the Search Agent.
    """
    ctx.logger.info(f"Orchestrator received search request: {msg.query}")
    
    # For now, simulate search results
    # In production, this would call the Search Agent
    mock_results = SearchResult(
        products=[
            {
                "name": "Red Bull 12-pack",
                "price": 21.99,
                "platform": "DoorDash",
                "eta": "25 min"
            },
            {
                "name": "Red Bull 12-pack", 
                "price": 19.49,
                "platform": "Instacart",
                "eta": "35 min"
            }
        ],
        source="mock",
        timestamp=datetime.now().isoformat()
    )
    
    await ctx.send(sender, mock_results)


@internal_protocol.on_message(CompareRequest)
async def handle_compare_request(ctx: Context, sender: str, msg: CompareRequest):
    """
    Handle comparison requests.
    In production, this would route to the Compare Agent.
    """
    ctx.logger.info(f"Orchestrator received compare request for: {msg.product_name}")
    
    # Find the best deal
    if msg.products:
        best = min(msg.products, key=lambda x: x.get("price", float("inf")))
        worst = max(msg.products, key=lambda x: x.get("price", 0))
        savings = worst.get("price", 0) - best.get("price", 0)
    else:
        best = {}
        savings = 0
    
    result = CompareResult(
        best_deal=best,
        all_options=msg.products,
        savings=savings
    )
    
    await ctx.send(sender, result)


@internal_protocol.on_message(OrderRequest)
async def handle_order_request(ctx: Context, sender: str, msg: OrderRequest):
    """
    Handle order requests.
    In production, this would coordinate with Payment Agent and MCPs.
    """
    ctx.logger.info(f"Orchestrator received order request for: {msg.product}")
    
    # Simulate order placement
    result = OrderResult(
        order_id=str(uuid4())[:8],
        total=msg.product.get("price", 0) + 1.00,  # +$1 service fee
        eta=msg.product.get("eta", "30 min"),
        status="confirmed"
    )
    
    await ctx.send(sender, result)


# Include the internal protocol
orchestrator_agent.include(internal_protocol, publish_manifest=True)


if __name__ == "__main__":
    orchestrator_agent.run()
