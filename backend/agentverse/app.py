"""
VoiceCart Agent for Agentverse
==============================
A unified voice-first commerce agent deployed on Fetch.ai Agentverse.

Features:
- Chat Protocol for ASI:One compatibility
- Payment Protocol for $1 USDC service fees
- Product search across DoorDash, Walmart via Bright Data
- Price comparison and best deal finding
- ASI:One LLM integration for intelligent responses

Deployment:
    1. Set environment variables in .env
    2. Run locally: python app.py
    3. Deploy on Render as Background Worker

Usage:
    python app.py
"""

import os
import json
import asyncio
import httpx
from datetime import datetime
from typing import Optional, List, Dict, Tuple, Any
from uuid import uuid4

from dotenv import load_dotenv
from openai import OpenAI

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.contrib.protocols.payment import (
    Funds,
    RequestPayment,
    CommitPayment,
    RejectPayment,
    CompletePayment,
    CancelPayment,
    payment_protocol_spec,
)
from uagents_core.utils.registration import (
    register_chat_agent,
    RegistrationRequestCredentials,
)

load_dotenv()

# =============================================================================
# Configuration
# =============================================================================

AGENT_NAME = "VoiceCart"
AGENT_SEED = os.getenv("AGENT_SEED_PHRASE", "voicecart-agentverse-treehacks-2026")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8001"))
AGENTVERSE_KEY = os.getenv("ILABS_AGENTVERSE_API_KEY", "")
ASI_API_KEY = os.getenv("ASI_API_KEY", "")
BRIGHTDATA_TOKEN = os.getenv("BRIGHTDATA_TOKEN", "")

# Service fee configuration
SERVICE_FEE = "1.00"
SERVICE_CURRENCY = "USDC"

# Timeout for external API calls
TOOL_TIMEOUT = 45

# ASI:One client (OpenAI-compatible)
asi_client = None
if ASI_API_KEY:
    asi_client = OpenAI(
        base_url="https://api.asi1.ai/v1",
        api_key=ASI_API_KEY,
    )

# =============================================================================
# Create Agent
# =============================================================================

agent = Agent(
    name=AGENT_NAME,
    seed=AGENT_SEED,
    port=AGENT_PORT,
    mailbox=True,
    handle_messages_concurrently=True,
)

# Protocols
chat_protocol = Protocol(spec=chat_protocol_spec)
payment_protocol = Protocol(spec=payment_protocol_spec, role="seller")

# State management
pending_orders: Dict[str, Dict[str, Any]] = {}
pending_payments: Dict[str, Dict[str, Any]] = {}

# =============================================================================
# README for Agentverse Discovery
# =============================================================================

README = """# VoiceCart - Voice-First Agentic Commerce

![tag:voicecart](https://img.shields.io/badge/voicecart-3D8BD3)
![tag:commerce](https://img.shields.io/badge/commerce-3D8BD3)
![tag:treehacks](https://img.shields.io/badge/treehacks-3D8BD3)
![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)

VoiceCart is a voice-first shopping agent that helps you discover and order products across multiple platforms.

## Features

- **Multi-Platform Search**: Search DoorDash, Walmart, Amazon, and more
- **Price Comparison**: Find the best deals automatically
- **Voice-First**: Optimized for natural language interaction
- **Fast Delivery**: Real-time ETAs from delivery platforms
- **Secure Payments**: $1 USDC service fee via Fetch.ai Payment Protocol

## How to Use

Simply tell me what you want:
- "Find me ramen"
- "Order a pizza"
- "I need coffee"
- "Get me headphones under $50"

I'll search across platforms and find you the best deal!

## Pricing

- **Search & Browse**: Free
- **Price Comparison**: Free  
- **Place Order**: $1 USDC service fee

## Built for TreeHacks 2026
"""

# =============================================================================
# Mock Product Database
# =============================================================================

MOCK_PRODUCTS = {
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
    "headphones": [
        {"name": "Sony WH-1000XM5", "price": 348.00, "platform": "Amazon", "eta": "Tomorrow"},
        {"name": "AirPods Pro 2", "price": 249.00, "platform": "Amazon", "eta": "Tomorrow"},
        {"name": "JBL Tune 510BT", "price": 29.95, "platform": "Walmart", "eta": "Pickup today"},
    ],
}

# =============================================================================
# Bright Data Integration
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
                            "eta": "1-2 days",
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
                        platform = site.replace(".com", "").replace("www.", "").title()
                        products.append({
                            "name": item.get("title", "Unknown"),
                            "description": item.get("description", ""),
                            "platform": platform,
                            "url": item.get("url", item.get("link", "")),
                            "price": 0,
                            "eta": "Varies",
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
    food_keywords = [
        "food", "eat", "hungry", "ramen", "pizza", "burger", "sushi", "coffee",
        "breakfast", "lunch", "dinner", "snack", "drink", "burrito", "taco",
        "sandwich", "salad", "soup", "noodle", "chicken", "beef", "poke"
    ]
    query_lower = query.lower()
    is_food_query = any(keyword in query_lower for keyword in food_keywords)
    
    if is_food_query:
        # Food query: prioritize DoorDash, also check Walmart for groceries
        results = await asyncio.gather(
            scrape_doordash(query),
            search_bright_data_google(query, "walmart.com"),
            return_exceptions=True
        )
    else:
        # Non-food: search Amazon and Walmart
        results = await asyncio.gather(
            search_bright_data_amazon(query),
            search_bright_data_google(query, "walmart.com"),
            return_exceptions=True
        )
    
    all_products: List[Dict[str, Any]] = []
    for result in results:
        if isinstance(result, list):
            all_products.extend(result)
    
    # Fallback to mock if no results
    if not all_products:
        return search_products_mock(query)
    
    return all_products


def search_products_mock(query: str) -> List[Dict[str, Any]]:
    """Search for products in the mock database."""
    query_lower = query.lower()
    results: List[Dict[str, Any]] = []
    
    for key, products in MOCK_PRODUCTS.items():
        if key in query_lower or query_lower in key:
            results.extend(products)
    
    return results


def find_best_deal(products: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Find the best deal from a list of products."""
    if not products:
        return {}
    # Filter products with valid prices, then find minimum
    priced = [p for p in products if p.get("price", 0) > 0]
    if priced:
        return min(priced, key=lambda x: x.get("price", float("inf")))
    return products[0]


# =============================================================================
# ASI:One LLM Integration
# =============================================================================

async def generate_asi_response(user_message: str, products: List[Dict[str, Any]]) -> str:
    """Generate intelligent response using ASI:One LLM."""
    if not asi_client:
        return None
    
    # Build context about found products
    product_context = ""
    if products:
        product_context = "\n\nFound products:\n"
        for p in products[:5]:
            product_context += f"- {p.get('name')}: ${p.get('price', 0):.2f} on {p.get('platform')}"
            if p.get('eta'):
                product_context += f" (ETA: {p.get('eta')})"
            if p.get('restaurant'):
                product_context += f" from {p.get('restaurant')}"
            product_context += "\n"
    
    try:
        response = asi_client.chat.completions.create(
            model="asi1",
            messages=[
                {
                    "role": "system",
                    "content": f"""You are VoiceCart, a fast and helpful voice-first shopping agent.
You help people discover and buy products across DoorDash, Walmart, Amazon, and more.
Be concise, friendly, and action-oriented. Always mention prices and ETAs.
If products were found, recommend the best deal and ask if they want to order.
Service fee is $1 USDC per order.
{product_context}"""
                },
                {"role": "user", "content": user_message}
            ],
            max_tokens=256,
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"ASI:One API error: {e}")
        return None


async def generate_response(message: str) -> Tuple[str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """
    Generate a response to the user's message.
    Returns: (response_text, products, best_deal)
    """
    message_lower = message.lower()
    
    # Search for products (use live Bright Data if configured)
    if BRIGHTDATA_TOKEN:
        products = await search_products_live(message)
    else:
        products = search_products_mock(message)
    
    # Try ASI:One for intelligent response
    if asi_client:
        asi_response = await generate_asi_response(message, products)
        if asi_response:
            best = find_best_deal(products) if products else None
            return asi_response, products, best
    
    # Fallback to rule-based response
    if products:
        best = find_best_deal(products)
        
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
            prices = [p.get("price", 0) for p in products if p.get("price", 0) > 0]
            if prices:
                response += f"Prices range from ${min(prices):.2f} to ${max(prices):.2f}. "
        
        response += "Want me to order the best deal? (Reply 'yes' to confirm - $1 service fee)"
        return response, products, best
    
    # Handle common intents
    if any(word in message_lower for word in ["order", "buy", "get", "find"]):
        return (
            "I can help you find that! What would you like? "
            "I search DoorDash, Walmart, Amazon, and more for the best prices.",
            [],
            None
        )
    
    if any(word in message_lower for word in ["recommend", "suggest", "hungry"]):
        return (
            "Based on what's popular nearby: "
            "Tonkotsu Ramen from Marufuku ($13.50 on DoorDash), "
            "or check out deals on electronics at Amazon and Walmart. What sounds good?",
            [],
            None
        )
    
    if any(word in message_lower for word in ["yes", "confirm", "order it", "do it"]):
        return (
            "Great! To complete your order, I'll collect a $1 USDC service fee. "
            "The order will be placed once payment is confirmed.",
            [],
            None
        )
    
    if any(word in message_lower for word in ["help", "what can you do", "hi", "hello"]):
        return (
            "Hey! I'm VoiceCart, your voice-first shopping agent. "
            "Tell me what you want and I'll find the best deal across DoorDash, Walmart, Amazon, and more. "
            "Try 'find me headphones' or 'order ramen'. Service fee is just $1 per order!",
            [],
            None
        )
    
    return (
        "Hey! I'm VoiceCart. Tell me what you want and I'll find the best deal. "
        "Try 'find me ramen' or 'order pizza'.",
        [],
        None
    )


# =============================================================================
# Chat Protocol Handlers
# =============================================================================

@chat_protocol.on_message(ChatMessage)
async def handle_chat(ctx: Context, sender: str, msg: ChatMessage):
    """Handle incoming chat messages from ASI:One or other agents."""
    ctx.logger.info(f"Received message from {sender}")
    
    # Send acknowledgement
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(),
            acknowledged_msg_id=msg.msg_id
        ),
    )
    
    # Extract text content
    text_parts = []
    for item in msg.content:
        if isinstance(item, TextContent):
            text_parts.append(item.text)
    
    user_text = " ".join(text_parts)
    ctx.logger.info(f"Processing: {user_text[:100]}...")
    
    # Generate response
    response_text, products, best_deal = await generate_response(user_text)
    
    # Store pending order if we found products
    if best_deal:
        order_ref = str(uuid4())[:8]
        pending_orders[sender] = {
            "reference": order_ref,
            "product": best_deal,
            "products": products,
            "timestamp": datetime.now().isoformat(),
        }
        ctx.logger.info(f"Stored pending order {order_ref} for {sender}")
    
    # Send response
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(),
            msg_id=uuid4(),
            content=[
                TextContent(type="text", text=response_text),
                EndSessionContent(type="end-session"),
            ]
        )
    )
    
    ctx.logger.info(f"Sent response to {sender}")


@chat_protocol.on_message(ChatAcknowledgement)
async def handle_chat_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    """Handle chat acknowledgements."""
    ctx.logger.debug(f"Received ack from {sender}")


# =============================================================================
# Payment Protocol Handlers
# =============================================================================

@payment_protocol.on_message(CommitPayment)
async def handle_payment_commit(ctx: Context, sender: str, msg: CommitPayment):
    """Handle payment commitment - user agreed to pay service fee."""
    ctx.logger.info(f"Payment committed by {sender}: {msg.transaction_id}")
    
    # Update pending payment status
    if msg.reference and msg.reference in pending_payments:
        pending_payments[msg.reference]["status"] = "committed"
        pending_payments[msg.reference]["transaction_id"] = msg.transaction_id
    
    # Complete the payment
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    
    # Process the order
    if sender in pending_orders:
        order = pending_orders[sender]
        product = order.get("product", {})
        
        # In production, this would call the MCP to place the actual order
        ctx.logger.info(f"Order placed: {product.get('name')} from {product.get('platform')}")
        
        # Build confirmation message
        restaurant_info = f" from {product.get('restaurant')}" if product.get('restaurant') else ""
        confirmation = (
            f"Order confirmed! {product.get('name')}{restaurant_info} "
            f"on {product.get('platform')} for ${product.get('price', 0):.2f} + $1.00 service fee. "
            f"Arriving in {product.get('eta', '30 min')}. Order ID: {order.get('reference')}"
        )
        
        await ctx.send(
            sender,
            ChatMessage(
                timestamp=datetime.now(),
                msg_id=uuid4(),
                content=[
                    TextContent(type="text", text=confirmation),
                    EndSessionContent(type="end-session"),
                ]
            )
        )
        
        # Clean up
        del pending_orders[sender]


@payment_protocol.on_message(RejectPayment)
async def handle_payment_reject(ctx: Context, sender: str, msg: RejectPayment):
    """Handle payment rejection."""
    ctx.logger.warning(f"Payment rejected by {sender}: {msg.reason}")
    
    # Notify user
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(),
            msg_id=uuid4(),
            content=[
                TextContent(
                    type="text",
                    text=f"Payment was declined. Order cancelled. Reason: {msg.reason or 'Not specified'}"
                ),
                EndSessionContent(type="end-session"),
            ]
        )
    )
    
    # Clean up pending order
    if sender in pending_orders:
        del pending_orders[sender]


# =============================================================================
# Agent Lifecycle
# =============================================================================

@agent.on_event("startup")
async def on_startup(ctx: Context):
    """Initialize agent and register with Agentverse on startup."""
    print("""
╔═══════════════════════════════════════════════════════════════════╗
║                                                                   ║
║  ██╗   ██╗ ██████╗ ██╗ ██████╗███████╗ ██████╗ █████╗ ██████╗████████╗  ║
║  ██║   ██║██╔═══██╗██║██╔════╝██╔════╝██╔════╝██╔══██╗██╔══██╗╚══██╔══╝  ║
║  ██║   ██║██║   ██║██║██║     █████╗  ██║     ███████║██████╔╝   ██║     ║
║  ╚██╗ ██╔╝██║   ██║██║██║     ██╔══╝  ██║     ██╔══██║██╔══██╗   ██║     ║
║   ╚████╔╝ ╚██████╔╝██║╚██████╗███████╗╚██████╗██║  ██║██║  ██║   ██║     ║
║    ╚═══╝   ╚═════╝ ╚═╝ ╚═════╝╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝     ║
║                                                                   ║
║              Voice-First Agentic Commerce                         ║
║              Powered by Fetch.ai Agentverse                       ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
    """)
    
    ctx.logger.info(f"VoiceCart Agent starting...")
    ctx.logger.info(f"Agent name: {ctx.agent.name}")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")
    ctx.logger.info(f"Port: {AGENT_PORT}")
    ctx.logger.info(f"Service fee: ${SERVICE_FEE} {SERVICE_CURRENCY}")
    ctx.logger.info("")
    
    # Log configuration status
    ctx.logger.info("Configuration:")
    ctx.logger.info(f"  - ASI:One API: {'✅ Configured' if ASI_API_KEY else '❌ Not configured (using fallback)'}")
    ctx.logger.info(f"  - Bright Data: {'✅ Configured' if BRIGHTDATA_TOKEN else '❌ Not configured (using mock data)'}")
    ctx.logger.info(f"  - Agentverse: {'✅ Configured' if AGENTVERSE_KEY else '❌ Not configured'}")
    ctx.logger.info("")
    
    # Register with Agentverse
    if AGENTVERSE_KEY and AGENT_SEED:
        try:
            register_chat_agent(
                AGENT_NAME,
                agent._endpoints[0].url if agent._endpoints else f"http://localhost:{AGENT_PORT}",
                active=True,
                credentials=RegistrationRequestCredentials(
                    agentverse_api_key=AGENTVERSE_KEY,
                    agent_seed_phrase=AGENT_SEED,
                ),
                readme=README,
                description="VoiceCart - Voice-first shopping agent that finds the best deals across DoorDash, Walmart, Amazon, and more. Built for TreeHacks 2026."
            )
            ctx.logger.info("✅ Registered with Agentverse successfully!")
        except Exception as e:
            ctx.logger.error(f"❌ Failed to register with Agentverse: {e}")
    else:
        ctx.logger.warning("⚠️ AGENTVERSE_KEY or AGENT_SEED not set, skipping Agentverse registration")
    
    ctx.logger.info("")
    ctx.logger.info("Chat with me on ASI:One: https://asi1.ai/chat")
    ctx.logger.info(f"Or use my address: {ctx.agent.address}")


# Include protocols
agent.include(chat_protocol, publish_manifest=True)
agent.include(payment_protocol, publish_manifest=True)


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    agent.run()
