"""
VoiceCart Search Agent
======================
Searches for products across multiple platforms using Bright Data MCP.

Capabilities:
- Search Amazon, Walmart, eBay via Bright Data
- Scrape DoorDash for food delivery
- Index results into Elasticsearch for semantic search
"""

import os
import json
import asyncio
import httpx
from datetime import datetime
from typing import Optional, List, Dict, Any

from uagents import Agent, Context, Protocol, Model

# Configuration
SEARCH_PORT = int(os.getenv("SEARCH_PORT", "8003"))
SEARCH_SEED = os.getenv("SEARCH_SEED", "voicecart-search-seed-treehacks-2026")
BRIGHTDATA_TOKEN = os.getenv("BRIGHTDATA_TOKEN", "")
ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Bright Data MCP URL
BRIGHTDATA_MCP_URL = f"https://mcp.brightdata.com/sse?token={BRIGHTDATA_TOKEN}&groups=advanced_scraping,ecommerce"

# Timeout for tool calls
TOOL_TIMEOUT = 45


# Message models
class ProductSearchRequest(Model):
    """Request to search for products."""
    query: str
    location: Optional[str] = None
    category: Optional[str] = None
    max_price: Optional[float] = None
    max_results: int = 10


class Product(Model):
    """A product from any platform."""
    name: str
    price: float
    platform: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    eta: Optional[str] = None
    rating: Optional[float] = None
    restaurant: Optional[str] = None
    url: Optional[str] = None


class ProductSearchResponse(Model):
    """Search results."""
    products: List[dict]
    total_found: int
    search_time_ms: int
    sources: List[str]


# Create the search agent
search_agent = Agent(
    name="VoiceCart-Search",
    seed=SEARCH_SEED,
    port=SEARCH_PORT,
    endpoint=[f"http://127.0.0.1:{SEARCH_PORT}/submit"],
)

# Search protocol
search_protocol = Protocol(name="VoiceCartSearch", version="0.1.0")


async def search_bright_data_amazon(query: str) -> List[Dict[str, Any]]:
    """
    Search Amazon using Bright Data MCP.
    """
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
                    "params": {
                        "keyword": query,
                        "url": "https://www.amazon.com"
                    }
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                products = []
                # Parse Amazon results
                if isinstance(data, list):
                    for item in data[:5]:
                        products.append({
                            "name": item.get("title", item.get("name", "Unknown")),
                            "price": float(item.get("price", 0)) if item.get("price") else 0,
                            "platform": "Amazon",
                            "url": item.get("url", ""),
                            "rating": item.get("rating"),
                            "image_url": item.get("image")
                        })
                return products
                
    except Exception as e:
        print(f"Bright Data Amazon search error: {e}")
    
    return []


async def search_bright_data_google(query: str, site: str = None) -> List[Dict[str, Any]]:
    """
    Search using Bright Data's search_engine tool (Google SERP).
    """
    if not BRIGHTDATA_TOKEN:
        return []
    
    search_query = f"{query} site:{site}" if site else query
    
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
                        "query": search_query,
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
                        # Extract price from title/description if possible
                        products.append({
                            "name": item.get("title", "Unknown"),
                            "description": item.get("description", ""),
                            "platform": site.replace(".com", "").title() if site else "Web",
                            "url": item.get("url", item.get("link", "")),
                            "price": 0  # Would need additional scraping for price
                        })
                return products
                
    except Exception as e:
        print(f"Bright Data Google search error: {e}")
    
    return []


async def scrape_doordash(query: str) -> List[Dict[str, Any]]:
    """
    Scrape DoorDash search results using Bright Data.
    """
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
                    "params": {
                        "url": f"https://www.doordash.com/search/store/{query}/"
                    }
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                # Parse markdown content for restaurant/food items
                markdown = data.get("markdown", str(data))
                products = parse_doordash_markdown(markdown, query)
                return products
                
    except Exception as e:
        print(f"Bright Data DoorDash scrape error: {e}")
    
    return []


def parse_doordash_markdown(markdown: str, query: str) -> List[Dict[str, Any]]:
    """
    Parse DoorDash markdown content to extract products.
    This is a simplified parser - in production would be more robust.
    """
    products = []
    
    # For now, return a structured result indicating DoorDash was searched
    # The actual parsing would depend on the markdown structure returned
    if markdown and len(markdown) > 100:
        products.append({
            "name": f"DoorDash results for '{query}'",
            "platform": "DoorDash",
            "description": markdown[:200] + "..." if len(markdown) > 200 else markdown,
            "price": 0,
            "eta": "25-35 min"
        })
    
    return products


async def search_elasticsearch(query: str, max_price: float = None) -> List[Dict[str, Any]]:
    """
    Search indexed products in Elasticsearch using semantic search.
    """
    if not ELASTICSEARCH_URL:
        return []
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            search_body = {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "multi_match": {
                                    "query": query,
                                    "fields": ["name^2", "description", "restaurant"]
                                }
                            }
                        ]
                    }
                },
                "size": 10
            }
            
            if max_price:
                search_body["query"]["bool"]["filter"] = [
                    {"range": {"price": {"lte": max_price}}}
                ]
            
            response = await client.post(
                f"{ELASTICSEARCH_URL}/restaurant-menus/_search",
                json=search_body,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                hits = response.json().get("hits", {}).get("hits", [])
                return [hit["_source"] for hit in hits]
                
    except Exception as e:
        print(f"Elasticsearch search error: {e}")
    
    return []


def get_mock_products(query: str) -> List[Dict[str, Any]]:
    """
    Return mock products for demo purposes when Bright Data is not configured.
    Focuses on food (DoorDash) and groceries (Walmart).
    """
    query_lower = query.lower()
    
    mock_db = {
        # Food items - DoorDash
        "red bull": [
            {"name": "Red Bull 12-pack", "price": 21.99, "platform": "DoorDash", "eta": "25 min", "restaurant": "7-Eleven"},
            {"name": "Red Bull 12-pack", "price": 19.49, "platform": "Walmart", "eta": "Pickup today"},
        ],
        "ramen": [
            {"name": "Tonkotsu Ramen", "price": 13.50, "platform": "DoorDash", "eta": "30 min", "restaurant": "Marufuku Ramen"},
            {"name": "Spicy Miso Ramen", "price": 14.00, "platform": "DoorDash", "eta": "25 min", "restaurant": "Marufuku Ramen"},
            {"name": "Shoyu Ramen", "price": 12.00, "platform": "DoorDash", "eta": "35 min", "restaurant": "Ramen Nagi"},
        ],
        "pizza": [
            {"name": "Pepperoni Pizza (Large)", "price": 18.99, "platform": "DoorDash", "eta": "35 min", "restaurant": "Domino's"},
            {"name": "Margherita Pizza", "price": 16.50, "platform": "DoorDash", "eta": "40 min", "restaurant": "Pizza My Heart"},
        ],
        "coffee": [
            {"name": "Iced Latte (Grande)", "price": 5.75, "platform": "DoorDash", "eta": "15 min", "restaurant": "Starbucks"},
            {"name": "Cold Brew", "price": 4.95, "platform": "DoorDash", "eta": "20 min", "restaurant": "Blue Bottle"},
        ],
        "burrito": [
            {"name": "Chicken Burrito", "price": 11.50, "platform": "DoorDash", "eta": "25 min", "restaurant": "Chipotle"},
            {"name": "Carnitas Burrito", "price": 12.99, "platform": "DoorDash", "eta": "30 min", "restaurant": "Taqueria"},
        ],
        "poke": [
            {"name": "Salmon Poke Bowl", "price": 12.00, "platform": "DoorDash", "eta": "25 min", "restaurant": "Pokeworks"},
            {"name": "Tuna Poke Bowl", "price": 13.50, "platform": "DoorDash", "eta": "30 min", "restaurant": "Pokeworks"},
        ],
        "burger": [
            {"name": "Double Cheeseburger", "price": 9.99, "platform": "DoorDash", "eta": "20 min", "restaurant": "Five Guys"},
            {"name": "Bacon Burger", "price": 11.50, "platform": "DoorDash", "eta": "25 min", "restaurant": "Shake Shack"},
        ],
        "sushi": [
            {"name": "Salmon Roll (8pc)", "price": 12.00, "platform": "DoorDash", "eta": "35 min", "restaurant": "Sushi Tomi"},
            {"name": "Dragon Roll", "price": 15.00, "platform": "DoorDash", "eta": "40 min", "restaurant": "Sushi Tomi"},
        ],
        # Groceries - Walmart
        "groceries": [
            {"name": "Grocery Bundle", "price": 45.00, "platform": "Walmart", "eta": "1 hour"},
        ],
        "milk": [
            {"name": "Whole Milk (1 gal)", "price": 4.29, "platform": "Walmart", "eta": "1 hour"},
            {"name": "Oat Milk", "price": 5.49, "platform": "Walmart", "eta": "1 hour"},
        ],
    }
    
    for key, products in mock_db.items():
        if key in query_lower:
            return products
    
    # Default: assume food, return DoorDash result
    return [
        {"name": f"Food delivery for '{query}'", "price": 15.00, "platform": "DoorDash", "eta": "30 min", "restaurant": "Local Restaurant"},
    ]


@search_protocol.on_message(ProductSearchRequest)
async def handle_search(ctx: Context, sender: str, msg: ProductSearchRequest):
    """Handle product search requests - prioritizes DoorDash for food, Walmart for groceries."""
    start_time = datetime.now()
    ctx.logger.info(f"Searching for: {msg.query}")
    
    all_products: List[Dict[str, Any]] = []
    sources: List[str] = []
    
    # Determine if this is a food query
    food_keywords = ["food", "eat", "hungry", "ramen", "pizza", "burger", "sushi", "coffee", 
                     "breakfast", "lunch", "dinner", "snack", "drink", "burrito", "taco",
                     "sandwich", "salad", "soup", "noodle", "chicken", "beef", "poke"]
    query_lower = msg.query.lower()
    is_food_query = any(keyword in query_lower for keyword in food_keywords)
    
    # Run searches in parallel
    if BRIGHTDATA_TOKEN:
        ctx.logger.info("Using Bright Data for live search...")
        
        if is_food_query:
            # Food query: prioritize DoorDash, also check Walmart for groceries
            ctx.logger.info("Food query detected - searching DoorDash + Walmart")
            search_tasks = [
                scrape_doordash(msg.query),  # Primary for food
                search_bright_data_google(msg.query, "walmart.com"),  # Groceries backup
            ]
            source_names = ["doordash", "walmart"]
        else:
            # Non-food: just Walmart for now (Shopify handles products via MCP)
            ctx.logger.info("Product query - searching Walmart")
            search_tasks = [
                search_bright_data_google(msg.query, "walmart.com"),
            ]
            source_names = ["walmart"]
        
        # Commented out Amazon/eBay for now - using Shopify MCP for products
        # search_bright_data_amazon(msg.query),
        # search_bright_data_google(msg.query, "ebay.com"),
        
        results = await asyncio.gather(*search_tasks, return_exceptions=True)
        
        # Process results
        for i, result in enumerate(results):
            if isinstance(result, list) and result:
                all_products.extend(result)
                sources.append(source_names[i])
    
    # Search Elasticsearch (indexed data)
    es_results = await search_elasticsearch(msg.query, msg.max_price)
    if es_results:
        all_products.extend(es_results)
        sources.append("elasticsearch")
    
    # Fallback to mock data if no results
    if not all_products:
        all_products = get_mock_products(msg.query)
        sources.append("mock")
    
    # Filter by max price if specified
    if msg.max_price:
        all_products = [p for p in all_products if p.get("price", 0) <= msg.max_price]
    
    # Limit results
    all_products = all_products[:msg.max_results]
    
    # Calculate search time
    search_time = int((datetime.now() - start_time).total_seconds() * 1000)
    
    response = ProductSearchResponse(
        products=all_products,
        total_found=len(all_products),
        search_time_ms=search_time,
        sources=sources
    )
    
    await ctx.send(sender, response)
    ctx.logger.info(f"Found {len(all_products)} products in {search_time}ms from {sources}")


@search_agent.on_event("startup")
async def on_startup(ctx: Context):
    """Log search agent startup."""
    ctx.logger.info(f"VoiceCart Search Agent starting...")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")
    ctx.logger.info(f"Bright Data configured: {bool(BRIGHTDATA_TOKEN)}")
    ctx.logger.info(f"Elasticsearch configured: {bool(ELASTICSEARCH_URL)}")


# Include the search protocol
search_agent.include(search_protocol, publish_manifest=True)


if __name__ == "__main__":
    search_agent.run()
