"""
VoiceCart Agent API Router
==========================
HTTP API endpoints for the Fetch.ai agent integration.
Bridges the Agentverse agents to the existing Claude/ElevenLabs backend.
"""

import os
import uuid
import asyncio
import httpx
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

# Configuration
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL", "")
BRIGHTDATA_TOKEN = os.getenv("BRIGHTDATA_TOKEN", "")

# Timeout for Bright Data calls
TOOL_TIMEOUT = 45

router = APIRouter(prefix="/api/agent", tags=["agent"])


# Request/Response Models
class AgentProcessRequest(BaseModel):
    """Request to process a user message through the agent."""
    message: str
    user_context: Dict[str, Any] = {}
    source: str = "web"  # web, agentverse, poke


class AgentProcessResponse(BaseModel):
    """Response from the agent."""
    response: str
    products: List[Dict[str, Any]] = []
    action: Optional[str] = None
    metadata: Dict[str, Any] = {}


class SearchRequest(BaseModel):
    """Request to search for products."""
    query: str
    location: Optional[str] = None
    max_price: Optional[float] = None
    max_results: int = 5


class SearchResponse(BaseModel):
    """Search results."""
    products: List[Dict[str, Any]]
    total: int
    source: str


class OrderRequest(BaseModel):
    """Request to place an order."""
    product: Dict[str, Any]
    platform: str
    user_id: str


class OrderResponse(BaseModel):
    """Order confirmation."""
    order_id: str
    total: float
    eta: str
    status: str
    service_fee: float = 1.00


# Mock product database for demo - focused on food (DoorDash) and groceries (Walmart)
MOCK_PRODUCTS = {
    # Food items - DoorDash
    "red bull": [
        {"name": "Red Bull 12-pack", "price": 21.99, "platform": "DoorDash", "eta": "25 min", "restaurant": "7-Eleven"},
        {"name": "Red Bull 12-pack", "price": 19.49, "platform": "Walmart", "eta": "Pickup today"},
    ],
    "ramen": [
        {"name": "Tonkotsu Ramen", "price": 13.50, "platform": "DoorDash", "eta": "30 min", "restaurant": "Marufuku Ramen"},
        {"name": "Spicy Miso Ramen", "price": 14.00, "platform": "DoorDash", "eta": "25 min", "restaurant": "Marufuku Ramen"},
    ],
    "pizza": [
        {"name": "Pepperoni Pizza", "price": 18.99, "platform": "DoorDash", "eta": "35 min", "restaurant": "Domino's"},
        {"name": "Margherita Pizza", "price": 16.50, "platform": "DoorDash", "eta": "40 min", "restaurant": "Pizza My Heart"},
    ],
    "coffee": [
        {"name": "Iced Latte", "price": 5.75, "platform": "DoorDash", "eta": "15 min", "restaurant": "Starbucks"},
        {"name": "Cold Brew", "price": 4.95, "platform": "DoorDash", "eta": "20 min", "restaurant": "Blue Bottle"},
    ],
    "burrito": [
        {"name": "Chicken Burrito", "price": 11.50, "platform": "DoorDash", "eta": "25 min", "restaurant": "Chipotle"},
        {"name": "Carnitas Burrito", "price": 12.99, "platform": "DoorDash", "eta": "30 min", "restaurant": "Taqueria"},
    ],
    "burger": [
        {"name": "Double Cheeseburger", "price": 9.99, "platform": "DoorDash", "eta": "20 min", "restaurant": "Five Guys"},
        {"name": "Bacon Burger", "price": 11.50, "platform": "DoorDash", "eta": "25 min", "restaurant": "Shake Shack"},
    ],
    "sushi": [
        {"name": "Salmon Roll (8pc)", "price": 12.00, "platform": "DoorDash", "eta": "35 min", "restaurant": "Sushi Tomi"},
        {"name": "Dragon Roll", "price": 15.00, "platform": "DoorDash", "eta": "40 min", "restaurant": "Sushi Tomi"},
    ],
    "poke": [
        {"name": "Salmon Poke Bowl", "price": 12.00, "platform": "DoorDash", "eta": "25 min", "restaurant": "Pokeworks"},
        {"name": "Tuna Poke Bowl", "price": 13.50, "platform": "DoorDash", "eta": "30 min", "restaurant": "Pokeworks"},
    ],
    # Groceries - Walmart
    "milk": [
        {"name": "Whole Milk (1 gal)", "price": 4.29, "platform": "Walmart", "eta": "1 hour"},
        {"name": "Oat Milk", "price": 5.49, "platform": "Walmart", "eta": "1 hour"},
    ],
}


# =============================================================================
# Bright Data Search Functions
# =============================================================================

async def search_bright_data_amazon(query: str) -> List[Dict[str, Any]]:
    """Search Amazon using Bright Data MCP."""
    if not BRIGHTDATA_TOKEN:
        return []
    
    try:
        async with httpx.AsyncClient(timeout=TOOL_TIMEOUT) as client:
            response = await client.post(
                "https://mcp.brightdata.com/request",
                headers={
                    "Authorization": f"Bearer {BRIGHTDATA_TOKEN}",
                    "Content-Type": "application/json"
                },
                json={
                    "tool": "web_data_amazon_product_search",
                    "params": {"keyword": query, "url": "https://www.amazon.com"}
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                products = []
                if isinstance(data, list):
                    for item in data[:5]:
                        products.append({
                            "name": item.get("title", item.get("name", "Unknown")),
                            "price": float(item.get("price", 0)) if item.get("price") else 0,
                            "platform": "Amazon",
                            "url": item.get("url", ""),
                            "rating": item.get("rating"),
                        })
                return products
    except Exception as e:
        print(f"Bright Data Amazon error: {e}")
    return []


async def search_bright_data_google(query: str, site: str) -> List[Dict[str, Any]]:
    """Search using Bright Data's Google SERP."""
    if not BRIGHTDATA_TOKEN:
        return []
    
    try:
        async with httpx.AsyncClient(timeout=TOOL_TIMEOUT) as client:
            response = await client.post(
                "https://mcp.brightdata.com/request",
                headers={
                    "Authorization": f"Bearer {BRIGHTDATA_TOKEN}",
                    "Content-Type": "application/json"
                },
                json={
                    "tool": "search_engine",
                    "params": {
                        "engine": "google",
                        "query": f"{query} site:{site}",
                        "num_results": 5
                    }
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                products = []
                results = data.get("results", data) if isinstance(data, dict) else data
                if isinstance(results, list):
                    for item in results[:5]:
                        products.append({
                            "name": item.get("title", "Unknown"),
                            "description": item.get("description", ""),
                            "platform": site.replace(".com", "").title(),
                            "url": item.get("url", item.get("link", "")),
                            "price": 0,
                        })
                return products
    except Exception as e:
        print(f"Bright Data Google error: {e}")
    return []


async def scrape_doordash(query: str) -> List[Dict[str, Any]]:
    """Scrape DoorDash using Bright Data."""
    if not BRIGHTDATA_TOKEN:
        return []
    
    try:
        async with httpx.AsyncClient(timeout=TOOL_TIMEOUT) as client:
            response = await client.post(
                "https://mcp.brightdata.com/request",
                headers={
                    "Authorization": f"Bearer {BRIGHTDATA_TOKEN}",
                    "Content-Type": "application/json"
                },
                json={
                    "tool": "scrape_as_markdown",
                    "params": {"url": f"https://www.doordash.com/search/store/{query}/"}
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                markdown = data.get("markdown", str(data))
                if markdown and len(markdown) > 100:
                    return [{
                        "name": f"DoorDash results for '{query}'",
                        "platform": "DoorDash",
                        "description": markdown[:200] + "...",
                        "price": 0,
                        "eta": "25-35 min"
                    }]
    except Exception as e:
        print(f"Bright Data DoorDash error: {e}")
    return []


async def search_products_live(query: str) -> List[Dict[str, Any]]:
    """Search products using Bright Data - prioritizes DoorDash for food, Walmart for groceries."""
    if not BRIGHTDATA_TOKEN:
        return search_products_mock(query)
    
    # Determine if this is a food query
    food_keywords = ["food", "eat", "hungry", "ramen", "pizza", "burger", "sushi", "coffee", 
                     "breakfast", "lunch", "dinner", "snack", "drink", "burrito", "taco",
                     "sandwich", "salad", "soup", "noodle", "chicken", "beef", "poke"]
    query_lower = query.lower()
    is_food_query = any(keyword in query_lower for keyword in food_keywords)
    
    if is_food_query:
        # Food query: prioritize DoorDash, also check Walmart for groceries
        results = await asyncio.gather(
            scrape_doordash(query),  # Primary for food
            search_bright_data_google(query, "walmart.com"),  # Groceries backup
            return_exceptions=True
        )
    else:
        # Non-food: just Walmart (Shopify handles products via MCP)
        results = await asyncio.gather(
            search_bright_data_google(query, "walmart.com"),
            return_exceptions=True
        )
    
    # Commented out Amazon/eBay - using Shopify MCP for products
    # search_bright_data_amazon(query),
    # search_bright_data_google(query, "ebay.com"),
    
    all_products: List[Dict[str, Any]] = []
    for result in results:
        if isinstance(result, list):
            all_products.extend(result)
    
    # Fallback to mock if no results
    if not all_products:
        return search_products_mock(query)
    
    return all_products


def search_products_mock(query: str, max_price: float = None) -> List[Dict[str, Any]]:
    """Search for products in the mock database."""
    query_lower = query.lower()
    results: List[Dict[str, Any]] = []
    
    for key, products in MOCK_PRODUCTS.items():
        if key in query_lower or query_lower in key:
            results.extend(products)
    
    # Filter by max price
    if max_price:
        results = [p for p in results if p.get("price", 0) <= max_price]
    
    return results


def search_products(query: str, max_price: float = None) -> List[Dict[str, Any]]:
    """Sync wrapper for mock search (for backward compatibility)."""
    return search_products_mock(query, max_price)


async def process_with_claude(message: str, context: dict = None) -> str:
    """
    Process a message using Claude API.
    This is the core reasoning engine for the agent.
    """
    if not ANTHROPIC_API_KEY:
        # Fallback to simple keyword matching for demo
        return generate_demo_response(message)
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 1024,
                    "system": """You are VoiceCart, a fast and helpful voice-first shopping agent. 
                    You help people discover and buy products. Be concise and action-oriented.
                    When users ask for products, search and present options with prices.
                    Always mention the platform (DoorDash, Instacart, etc.) and price.""",
                    "messages": [
                        {"role": "user", "content": message}
                    ]
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                return data["content"][0]["text"]
            else:
                return generate_demo_response(message)
                
    except Exception as e:
        print(f"Claude API error: {e}")
        return generate_demo_response(message)


def generate_demo_response(message: str) -> str:
    """Generate a demo response based on keywords."""
    message_lower = message.lower()
    
    # Search for products
    products = search_products(message)
    
    if products:
        # Find best deal
        best = min(products, key=lambda x: x.get("price", float("inf")))
        
        response = f"Found {len(products)} options! "
        
        if best.get("restaurant"):
            response += f"Best deal: {best['name']} from {best['restaurant']} on {best['platform']} "
        else:
            response += f"Best deal: {best['name']} on {best['platform']} "
        
        if best.get("price", 0) > 0:
            response += f"for ${best['price']:.2f}"
        
        if best.get("eta"):
            response += f", arriving in {best['eta']}. "
        else:
            response += ". "
        
        if len(products) > 1:
            other = [p for p in products if p != best][0]
            if other.get("price", 0) > 0:
                response += f"Also available on {other['platform']} for ${other['price']:.2f}. "
        
        response += "Want me to order the best deal?"
        return response
    
    # Handle common intents
    if any(word in message_lower for word in ["order", "buy", "get", "find"]):
        return "I can help you find that! I search Amazon, Walmart, eBay, and DoorDash for the best prices. What are you looking for?"
    
    if any(word in message_lower for word in ["recommend", "suggest", "hungry"]):
        return "Based on what's popular: Tonkotsu Ramen ($13.50 on DoorDash), or check Amazon/Walmart for electronics deals. What sounds good?"
    
    if any(word in message_lower for word in ["cheap", "budget", "affordable"]):
        return "Looking for deals! I'll search Amazon, Walmart, and eBay to find you the best price. What are you looking for?"
    
    return "Hey! I'm VoiceCart. Tell me what you want and I'll find the best deal across Amazon, Walmart, eBay, and DoorDash. Try 'find me headphones' or 'order ramen'."


@router.post("/process", response_model=AgentProcessResponse)
async def process_message(request: AgentProcessRequest):
    """
    Process a user message through the VoiceCart agent.
    This endpoint is called by the Fetch.ai Gateway Agent.
    """
    # Process with Claude (or demo fallback)
    response_text = await process_with_claude(request.message, request.user_context)
    
    # Search for relevant products
    products = search_products(request.message)
    
    # Determine action
    action = None
    if products:
        action = "show_products"
    
    return AgentProcessResponse(
        response=response_text,
        products=products,
        action=action,
        metadata={
            "source": request.source,
            "timestamp": datetime.now().isoformat(),
            "products_found": len(products),
        }
    )


@router.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest):
    """Search for products across platforms using Bright Data."""
    # Use live search if Bright Data is configured
    if BRIGHTDATA_TOKEN:
        products = await search_products_live(request.query)
        source = "bright_data"
    else:
        products = search_products_mock(request.query, request.max_price)
        source = "mock"
    
    # Filter by max price if specified
    if request.max_price:
        products = [p for p in products if p.get("price", 0) <= request.max_price or p.get("price", 0) == 0]
    
    # Limit results
    products = products[:request.max_results]
    
    return SearchResponse(
        products=products,
        total=len(products),
        source=source
    )


@router.post("/order", response_model=OrderResponse)
async def place_order(request: OrderRequest):
    """
    Place an order for a product.
    In production, this would:
    1. Collect $1 USDC service fee via Fetch.ai Payment Protocol
    2. Place order via platform MCP (DoorDash, Instacart, etc.)
    3. Pay merchant via Visa MCP
    """
    product_price = request.product.get("price", 0)
    service_fee = 1.00
    total = product_price + service_fee
    
    return OrderResponse(
        order_id=str(uuid.uuid4())[:8],
        total=total,
        eta=request.product.get("eta", "30 min"),
        status="confirmed",
        service_fee=service_fee,
    )


@router.get("/health")
async def health():
    """Health check for the agent API."""
    return {
        "status": "healthy",
        "anthropic_configured": bool(ANTHROPIC_API_KEY),
        "elasticsearch_configured": bool(ELASTICSEARCH_URL),
        "brightdata_configured": bool(BRIGHTDATA_TOKEN),
    }
