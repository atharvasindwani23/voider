"""
VoiceCart Agent for Agentverse
==============================
A unified voice-first commerce agent deployed on Fetch.ai Agentverse.

CRITICAL: This agent requires Bright Data MCP server connected to your ASI:One account.
The agent uses ASI:One's LLM which will automatically access MCP tools when needed.

Features:
- Chat Protocol for ASI:One compatibility
- Payment Protocol for $1 USDC service fees
- Real-time product search via Bright Data MCP (langchain adapter)
- Price comparison and best deal finding
"""

import os
import json
import asyncio
import logging
from datetime import datetime
from typing import Optional, List, Dict, Tuple, Any
from uuid import uuid4

from dotenv import load_dotenv
from openai import OpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient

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

# Suppress MCP progress validation spam
logging.getLogger().setLevel(logging.ERROR)

# =============================================================================
# Configuration
# =============================================================================

AGENT_NAME = "VoiceCart"
AGENT_SEED = os.getenv("AGENT_SEED_PHRASE", "voicecart-agentverse-seed-treehacks-2026")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8001"))
AGENTVERSE_KEY = os.getenv("ILABS_AGENTVERSE_API_KEY", "")

BRIGHTDATA_TOKEN = os.getenv("BRIGHTDATA_TOKEN", "")
ASI_API_KEY = os.getenv("ASI_API_KEY", "")

# Service fee configuration
SERVICE_FEE = "1.00"
SERVICE_CURRENCY = "USDC"

# ASI:One client (OpenAI-compatible)
asi_client = None
if ASI_API_KEY:
    asi_client = OpenAI(
        base_url="https://api.asi1.ai/v1",
        api_key=ASI_API_KEY,
    )

# MCP client for Bright Data
mcp_client = None
tool_map = {}

if BRIGHTDATA_TOKEN:
    mcp_url = f"https://mcp.brightdata.com/sse?token={BRIGHTDATA_TOKEN}&groups=advanced_scraping,ecommerce"
    mcp_client = MultiServerMCPClient({
        "brightdata": {
            "transport": "sse",
            "url": mcp_url,
        }
    })

# =============================================================================
# Create Agent with EXPLICIT NAME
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
conversation_history: Dict[str, List[Dict[str, str]]] = {}

# =============================================================================
# README for Agentverse Discovery
# =============================================================================

README = """# VoiceCart - Voice-First Agentic Commerce

![tag:voicecart](https://img.shields.io/badge/voicecart-3D8BD3)
![tag:commerce](https://img.shields.io/badge/commerce-3D8BD3)
![tag:treehacks](https://img.shields.io/badge/treehacks-3D8BD3)
![tag:shopping](https://img.shields.io/badge/shopping-3D8BD3)

VoiceCart is a voice-first shopping agent powered by ASI:One and Bright Data MCP that helps you discover and order products across multiple platforms with **REAL-TIME pricing**.

## ⚡ Features

- **Multi-Platform Search**: DoorDash, Walmart, Amazon, and more
- **Real-Time Data**: Live product prices via Bright Data MCP
- **Price Comparison**: Automatically find the best deals
- **Voice-First**: Natural language interaction
- **Fast Delivery**: Real-time ETAs from delivery platforms
- **Secure Payments**: $1 USDC service fee via Fetch.ai Payment Protocol

## 🛒 How to Use

Just tell me what you want in natural language:

```
"Find me wireless headphones under $100"
"I want ramen delivered to Stanford"
"Compare Red Bull prices"
"Order me a pizza"
"Get me coffee from nearby"
```

I'll search across platforms and find you the best deal with real prices!

## 💰 Pricing

- **Search & Browse**: FREE
- **Price Comparison**: FREE
- **Place Order**: $1 USDC service fee

## 🔧 Technical Details

**Powered by:**
- ASI:One LLM for intelligent responses
- Bright Data MCP for real-time product data
- Fetch.ai Agentverse for agent orchestration
- Payment Protocol for secure transactions

**Data Sources:**
- Amazon (via Bright Data)
- Walmart (via Bright Data)
- DoorDash (via Bright Data)
- More platforms coming soon!

## 🏆 Built for TreeHacks 2026

Created with ❤️ by the VoiceCart team
"""

# =============================================================================
# Bright Data MCP Tool Calling
# =============================================================================

async def initialize_mcp_tools():
    """Initialize Bright Data MCP tools via langchain adapter."""
    global tool_map
    
    if not mcp_client:
        return False
    
    try:
        print("🔗 Connecting to Bright Data MCP...")
        tools = await mcp_client.get_tools()
        tool_map = {tool.name: tool for tool in tools}
        print(f"✅ Loaded {len(tool_map)} Bright Data tools")
        return True
    except Exception as e:
        print(f"❌ Failed to initialize MCP tools: {e}")
        return False


async def safe_tool_call(tool, payload, name):
    """Execute a tool call with 45-second timeout."""
    try:
        result = await asyncio.wait_for(
            tool.ainvoke(payload),
            timeout=45
        )
        return name, result
    except asyncio.TimeoutError:
        return name, {"error": "Timed out after 45 seconds"}
    except Exception as e:
        return name, {"error": str(e)}


async def search_products_with_mcp(user_message: str) -> Dict[str, Any]:
    """Search products across multiple platforms using Bright Data MCP."""
    if not tool_map:
        return {"error": "MCP tools not initialized"}
    
    tasks = []
    
    # Amazon search
    if "web_data_amazon_product_search" in tool_map:
        tasks.append(
            safe_tool_call(
                tool_map["web_data_amazon_product_search"],
                {"keyword": user_message, "url": "https://www.amazon.com"},
                "amazon"
            )
        )
    
    # Walmart via Google SERP
    if "search_engine" in tool_map:
        tasks.append(
            safe_tool_call(
                tool_map["search_engine"],
                {
                    "engine": "google",
                    "query": f"{user_message} site:walmart.com",
                    "num_results": 5
                },
                "walmart"
            )
        )
        
        # DoorDash scrape
        tasks.append(
            safe_tool_call(
                tool_map["scrape_as_markdown"],
                {"url": f"https://www.doordash.com/search/store/{user_message}/"},
                "doordash"
            )
        )
    
    results_list = await asyncio.gather(*tasks)
    return {name: data for name, data in results_list}


def asi_one_compare(user_query: str, data: Dict[str, Any], sender: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Use ASI:One to compare search results and find best deal."""
    if not asi_client:
        return "⚠️ ASI:One API not configured", None
    
    if sender not in conversation_history:
        conversation_history[sender] = []
    
    messages = [
        {
            "role": "system",
            "content": """You are VoiceCart, a fast and helpful voice-first shopping agent.

YOUR MISSION:
Help users find and order products across DoorDash, Walmart, Amazon, and other platforms using REAL-TIME data from Bright Data.

SEARCH RESULTS PROVIDED:
You are given live marketplace data from Amazon, Walmart, and DoorDash searches. Analyze this data to find the best deal.

RESPONSE FORMAT:
Be concise (2-4 sentences max). Always include:
- Specific product names
- Exact prices (e.g., "$29.99")
- Platform names (Amazon, Walmart, DoorDash)
- For food: restaurant name and ETA
- The best deal recommendation

Example response:
"Found 3 options! Best deal: Sony WH-1000XM5 on Amazon for $348.00 (normally $399). Also available on Walmart for $359.99. Want me to order the Amazon one? ($1 service fee)"

CRITICAL RULES:
- ALWAYS use the provided marketplace data - never make up prices
- Compare prices when multiple results exist
- Highlight the cheapest option as "best deal"
- End with clear call-to-action"""
        }
    ]
    
    # Add conversation history (last 5 messages)
    messages.extend(conversation_history[sender][-5:])
    
    # Add current user message with search results
    messages.append({
        "role": "user",
        "content": f"{user_query}\n\nMarketplace data:\n{json.dumps(data, indent=2)}"
    })
    
    try:
        response = asi_client.chat.completions.create(
            model="asi1",
            messages=messages,
            max_tokens=400,
            temperature=0.7,
        )
        
        response_text = response.choices[0].message.content
        
        # Update conversation history
        conversation_history[sender].append({"role": "user", "content": user_query})
        conversation_history[sender].append({"role": "assistant", "content": response_text})
        
        # Parse best deal
        best_deal = parse_best_deal_from_response(response_text)
        
        return response_text, best_deal
        
    except Exception as e:
        error_msg = str(e)
        print(f"❌ ASI:One API error: {error_msg}")
        
        if "api_key" in error_msg.lower() or "unauthorized" in error_msg.lower():
            return "⚠️ ASI:One API key is invalid. Please check your ASI_API_KEY environment variable.", None
        elif "rate" in error_msg.lower() or "limit" in error_msg.lower():
            return "⚠️ Rate limit reached. Please try again in a moment.", None
        else:
            return f"⚠️ Search temporarily unavailable. Error: {error_msg[:100]}", None


async def search_with_mcp_and_asi_one(user_message: str, sender: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Search via MCP and analyze with ASI:One."""
    if not tool_map:
        return (
            "⚠️ VoiceCart requires Bright Data MCP configured. "
            "Please set BRIGHTDATA_TOKEN environment variable.",
            None
        )
    
    try:
        # Search via MCP
        search_results = await search_products_with_mcp(user_message)
        
        # Analyze with ASI:One
        response_text, best_deal = asi_one_compare(user_message, search_results, sender)
        
        return response_text, best_deal
    except Exception as e:
        return f"⚠️ Search error: {str(e)[:100]}", None


def parse_best_deal_from_response(response_text: str) -> Optional[Dict[str, Any]]:
    """Parse product information from ASI:One response."""
    import re
    
    price_matches = re.findall(r'\$(\d+\.?\d{0,2})', response_text)
    if not price_matches:
        return None
    
    platforms = ['Amazon', 'Walmart', 'DoorDash', 'Instacart', 'Target']
    found_platform = None
    for platform in platforms:
        if platform in response_text:
            found_platform = platform
            break
    
    if not found_platform or not price_matches:
        return None
    
    best_price = float(price_matches[0])
    
    product_pattern = r'([^.!?]*?)\s+(?:on|from)\s+' + found_platform
    product_match = re.search(product_pattern, response_text)
    product_name = product_match.group(1).strip() if product_match else "Selected item"
    
    product_name = product_name.replace("Best deal:", "").replace("Found:", "").strip()
    if product_name.startswith(":"):
        product_name = product_name[1:].strip()
    
    eta_pattern = r'(?:arriving|ETA|delivery)(?:\s+in)?\s+(\d+[-\s]\d+\s+(?:min|minutes|hour|hours|days?))'
    eta_match = re.search(eta_pattern, response_text, re.IGNORECASE)
    eta = eta_match.group(1) if eta_match else None
    
    return {
        "name": product_name,
        "price": best_price,
        "platform": found_platform,
        "eta": eta,
        "description": response_text[:200]
    }


async def generate_response(message: str, sender: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Generate response to user message."""
    message_lower = message.lower()
    
    # Handle order confirmation
    if any(word in message_lower for word in ["yes", "confirm", "order it", "do it", "sure", "ok", "yeah"]):
        if sender in pending_orders:
            return (
                "Great! To complete your order, I need to collect the $1 USDC service fee. "
                "I'll send you a payment request now. Please approve it to finalize your order.",
                pending_orders[sender].get("product")
            )
        else:
            return ("I don't have a pending order for you. What would you like me to find?", None)
    
    # Handle help/greeting
    if len(message.split()) <= 5:
        if any(word in message_lower for word in ["help", "what can you do", "?"]):
            return (
                "Hey! I'm VoiceCart 🛒 - I search DoorDash, Walmart, Amazon and more to find you the best deals with REAL prices. "
                "Try: 'find ramen near Stanford' or 'headphones under $50' or 'compare Red Bull prices'",
                None
            )
        
        if any(word in message_lower for word in ["hi", "hello", "hey"]) and len(message.split()) <= 2:
            return (
                "Hi! Tell me what you're looking for and I'll find the best deal. "
                "Try: 'pizza delivery' or 'wireless mouse under $30'",
                None
            )
    
    # Search via MCP + ASI:One
    return await search_with_mcp_and_asi_one(message, sender)


# =============================================================================
# Chat Protocol Handlers
# =============================================================================

@chat_protocol.on_message(ChatMessage)
async def handle_chat(ctx: Context, sender: str, msg: ChatMessage):
    """Handle incoming chat messages."""
    ctx.logger.info(f"📨 Received message from {sender}")
    
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(),
            acknowledged_msg_id=msg.msg_id
        ),
    )
    
    text_parts = []
    for item in msg.content:
        if isinstance(item, TextContent):
            text_parts.append(item.text)
    
    user_text = " ".join(text_parts)
    ctx.logger.info(f"💬 User: {user_text[:100]}...")
    
    response_text, best_deal = await generate_response(user_text, sender)
    
    ctx.logger.info(f"🤖 Response: {response_text[:100]}...")
    
    if best_deal and best_deal.get("price", 0) > 0:
        order_ref = str(uuid4())[:8]
        pending_orders[sender] = {
            "reference": order_ref,
            "product": best_deal,
            "timestamp": datetime.now().isoformat(),
        }
    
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
    
    ctx.logger.info(f"✅ Sent response to {sender}")


@chat_protocol.on_message(ChatAcknowledgement)
async def handle_chat_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    """Handle chat acknowledgements."""
    ctx.logger.debug(f"✓ Received ack from {sender}")


# =============================================================================
# Payment Protocol Handlers
# =============================================================================

@payment_protocol.on_message(CommitPayment)
async def handle_payment_commit(ctx: Context, sender: str, msg: CommitPayment):
    """Handle payment commitment."""
    ctx.logger.info(f"💳 Payment committed by {sender}: {msg.transaction_id}")
    
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    
    if sender in pending_orders:
        order = pending_orders[sender]
        product = order.get("product", {})
        
        confirmation = (
            f"✅ Order confirmed! {product.get('name')} "
            f"on {product.get('platform')} for ${product.get('price', 0):.2f} + $1.00 service fee. "
        )
        
        if product.get('eta'):
            confirmation += f"ETA: {product.get('eta')}. "
        
        confirmation += f"Order ID: {order.get('reference')}. Thank you for using VoiceCart!"
        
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
        
        del pending_orders[sender]
        if sender in conversation_history:
            del conversation_history[sender]
    else:
        ctx.logger.warning(f"⚠️ No pending order found for {sender}")


@payment_protocol.on_message(RejectPayment)
async def handle_payment_reject(ctx: Context, sender: str, msg: RejectPayment):
    """Handle payment rejection."""
    ctx.logger.warning(f"❌ Payment rejected by {sender}: {msg.reason}")
    
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(),
            msg_id=uuid4(),
            content=[
                TextContent(
                    type="text",
                    text=f"Payment declined. Order cancelled. Reason: {msg.reason or 'Not specified'}. Feel free to search again!"
                ),
                EndSessionContent(type="end-session"),
            ]
        )
    )
    
    if sender in pending_orders:
        del pending_orders[sender]


# =============================================================================
# Agent Lifecycle
# =============================================================================

@agent.on_event("startup")
async def on_startup(ctx: Context):
    """Initialize agent on startup."""
    print("""
╔═══════════════════════════════════════════════════════════════════╗
║  ██╗   ██╗ ██████╗ ██╗ ██████╗███████╗ ██████╗ █████╗ ██████╗████████╗  ║
║  ██║   ██║██╔═══██╗██║██╔════╝██╔════╝██╔════╝██╔══██╗██╔══██╗╚══██╔══╝  ║
║  ██║   ██║██║   ██║██║██║     █████╗  ██║     ███████║██████╔╝   ██║     ║
║  ╚██╗ ██╔╝██║   ██║██║██║     ██╔══╝  ██║     ██╔══██║██╔══██╗   ██║     ║
║   ╚████╔╝ ╚██████╔╝██║╚██████╗███████╗╚██████╗██║  ██║██║  ██║   ██║     ║
║    ╚═══╝   ╚═════╝ ╚═╝ ╚═════╝╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝     ║
║                   Voice-First Agentic Commerce                    ║
║             Powered by ASI:One + Bright Data MCP                  ║
╚═══════════════════════════════════════════════════════════════════╝
    """)
    
    ctx.logger.info("🚀 VoiceCart Agent starting...")
    ctx.logger.info(f"📛 Agent name: {ctx.agent.name}")
    ctx.logger.info(f"🏠 Agent address: {ctx.agent.address}")
    ctx.logger.info(f"🔌 Port: {AGENT_PORT}")
    ctx.logger.info("")
    
    # Initialize MCP tools
    mcp_ready = await initialize_mcp_tools()
    
    ctx.logger.info("📋 Configuration Status:")
    ctx.logger.info(f"   {'✅' if BRIGHTDATA_TOKEN else '❌'} Bright Data MCP: {'Configured' if BRIGHTDATA_TOKEN else 'NOT CONFIGURED'}")
    ctx.logger.info(f"   {'✅' if ASI_API_KEY else '❌'} ASI:One API: {'Configured' if ASI_API_KEY else 'NOT CONFIGURED'}")
    ctx.logger.info(f"   {'✅' if mcp_ready else '⚠️'} MCP Tools: {'Initialized' if mcp_ready else 'Pending'}")
    ctx.logger.info(f"   {'✅' if AGENTVERSE_KEY else '❌'} Agentverse API: {'Configured' if AGENTVERSE_KEY else 'NOT CONFIGURED'}")
    ctx.logger.info("")
    
    # Register with Agentverse
    if AGENTVERSE_KEY and AGENT_SEED:
        try:
            ctx.logger.info("📡 Registering with Agentverse...")
            register_chat_agent(
                "VoiceCart",
                agent._endpoints[0].url if agent._endpoints else f"http://localhost:{AGENT_PORT}",
                active=True,
                credentials=RegistrationRequestCredentials(
                    agentverse_api_key=AGENTVERSE_KEY,
                    agent_seed_phrase=AGENT_SEED,
                ),
                readme=README,
                description="VoiceCart - Voice-first shopping agent with real-time product search via ASI:One and Bright Data MCP. Find best deals across DoorDash, Walmart, Amazon. Built for TreeHacks 2026."
            )
            ctx.logger.info("✅ Registered with Agentverse!")
        except Exception as e:
            ctx.logger.error(f"❌ Agentverse registration failed: {e}")
    
    ctx.logger.info("")
    ctx.logger.info("=" * 70)
    ctx.logger.info("🎉 VoiceCart is LIVE!")
    ctx.logger.info("=" * 70)


agent.include(chat_protocol, publish_manifest=True)
agent.include(payment_protocol, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
