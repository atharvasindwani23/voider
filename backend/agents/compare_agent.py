"""
VoiceCart Compare Agent
=======================
Compares prices across platforms and finds the best deals.

Capabilities:
- Compare prices from multiple sources
- Factor in delivery fees and ETAs
- Rank by total cost or fastest delivery
- Apply user preferences (budget, speed priority)
"""

import os
import re
from datetime import datetime
from typing import Optional, List

from uagents import Agent, Context, Protocol, Model

# Configuration
COMPARE_PORT = int(os.getenv("COMPARE_PORT", "8004"))
COMPARE_SEED = os.getenv("COMPARE_SEED", "voicecart-compare-seed-treehacks-2026")


# Message models
class PriceCompareRequest(Model):
    """Request to compare prices."""
    products: List[dict]
    sort_by: str = "price"  # price, eta, rating
    include_fees: bool = True


class PriceCompareResponse(Model):
    """Comparison results."""
    best_deal: dict
    ranked_options: List[dict]
    total_savings: float
    comparison_summary: str


class DealAnalysis(Model):
    """Detailed analysis of a deal."""
    product: dict
    total_cost: float
    value_score: float
    recommendation: str


# Create the compare agent
compare_agent = Agent(
    name="VoiceCart-Compare",
    seed=COMPARE_SEED,
    port=COMPARE_PORT,
    endpoint=[f"http://127.0.0.1:{COMPARE_PORT}/submit"],
)

# Compare protocol
compare_protocol = Protocol(name="VoiceCartCompare", version="0.1.0")


def calculate_total_cost(product: dict, include_fees: bool = True) -> float:
    """Calculate total cost including delivery fees."""
    base_price = product.get("price", 0)
    
    if include_fees:
        # Estimate delivery fees by platform
        platform = product.get("platform", "").lower()
        delivery_fees = {
            "doordash": 3.99,
            "uber eats": 4.49,
            "instacart": 5.99,
            "grubhub": 3.49,
        }
        fee = delivery_fees.get(platform, 2.99)
        return base_price + fee
    
    return base_price


def parse_eta_minutes(eta: str) -> int:
    """Parse ETA string to minutes."""
    if not eta:
        return 60  # Default 1 hour
    
    eta_lower = eta.lower()
    
    # Extract number from string like "25 min" or "30-40 min"
    numbers = re.findall(r'\d+', eta_lower)
    
    if numbers:
        # If range, take the average
        if len(numbers) >= 2:
            return (int(numbers[0]) + int(numbers[1])) // 2
        return int(numbers[0])
    
    return 60


def calculate_value_score(product: dict) -> float:
    """
    Calculate a value score (0-100) based on price, rating, and ETA.
    Higher is better.
    """
    price = product.get("price", 0)
    rating = product.get("rating", 4.0)
    eta_minutes = parse_eta_minutes(product.get("eta", "30 min"))
    
    # Normalize factors (lower price = higher score, higher rating = higher score, lower eta = higher score)
    price_score = max(0, 100 - (price * 3))  # $0 = 100, $33+ = 0
    rating_score = (rating / 5.0) * 100
    eta_score = max(0, 100 - (eta_minutes * 1.5))  # 0 min = 100, 67+ min = 0
    
    # Weighted average
    return (price_score * 0.5) + (rating_score * 0.3) + (eta_score * 0.2)


def generate_comparison_summary(products: List[dict], best: dict) -> str:
    """Generate a human-readable comparison summary."""
    if not products:
        return "No products to compare."
    
    if len(products) == 1:
        return f"Found {products[0].get('name')} on {products[0].get('platform')} for ${products[0].get('price', 0):.2f}."
    
    platforms = list(set(p.get("platform", "Unknown") for p in products))
    prices = [p.get("price", 0) for p in products]
    min_price = min(prices)
    max_price = max(prices)
    savings = max_price - min_price
    
    summary = f"Compared {len(products)} options across {', '.join(platforms)}. "
    summary += f"Prices range from ${min_price:.2f} to ${max_price:.2f}. "
    
    if savings > 0:
        summary += f"Best deal saves you ${savings:.2f} by ordering from {best.get('platform')}."
    else:
        summary += f"All options are similarly priced."
    
    return summary


@compare_protocol.on_message(PriceCompareRequest)
async def handle_compare(ctx: Context, sender: str, msg: PriceCompareRequest):
    """Handle price comparison requests."""
    ctx.logger.info(f"Comparing {len(msg.products)} products, sort by: {msg.sort_by}")
    
    if not msg.products:
        response = PriceCompareResponse(
            best_deal={},
            ranked_options=[],
            total_savings=0,
            comparison_summary="No products provided for comparison."
        )
        await ctx.send(sender, response)
        return
    
    # Calculate total costs and value scores
    analyzed_products = []
    for product in msg.products:
        total_cost = calculate_total_cost(product, msg.include_fees)
        value_score = calculate_value_score(product)
        
        analyzed = {
            **product,
            "total_cost": total_cost,
            "value_score": value_score,
        }
        analyzed_products.append(analyzed)
    
    # Sort based on criteria
    if msg.sort_by == "price":
        analyzed_products.sort(key=lambda x: x.get("total_cost", float("inf")))
    elif msg.sort_by == "eta":
        analyzed_products.sort(key=lambda x: parse_eta_minutes(x.get("eta", "60 min")))
    elif msg.sort_by == "rating":
        analyzed_products.sort(key=lambda x: x.get("rating", 0), reverse=True)
    elif msg.sort_by == "value":
        analyzed_products.sort(key=lambda x: x.get("value_score", 0), reverse=True)
    
    # Get best deal and calculate savings
    best_deal = analyzed_products[0] if analyzed_products else {}
    
    if len(analyzed_products) >= 2:
        total_savings = analyzed_products[-1].get("total_cost", 0) - analyzed_products[0].get("total_cost", 0)
    else:
        total_savings = 0
    
    # Generate summary
    summary = generate_comparison_summary(msg.products, best_deal)
    
    response = PriceCompareResponse(
        best_deal=best_deal,
        ranked_options=analyzed_products,
        total_savings=total_savings,
        comparison_summary=summary
    )
    
    await ctx.send(sender, response)
    ctx.logger.info(f"Best deal: {best_deal.get('name')} at ${best_deal.get('total_cost', 0):.2f}")


@compare_agent.on_event("startup")
async def on_startup(ctx: Context):
    """Log compare agent startup."""
    ctx.logger.info(f"VoiceCart Compare Agent starting...")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")


# Include the compare protocol
compare_agent.include(compare_protocol, publish_manifest=True)


if __name__ == "__main__":
    compare_agent.run()
