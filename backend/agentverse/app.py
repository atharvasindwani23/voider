"""
VoiceCart Agent for Agentverse
==============================
A unified voice-first commerce agent deployed on Fetch.ai Agentverse.

CRITICAL: This agent requires Bright Data MCP server connected to your ASI:One account.
The agent uses ASI:One's LLM which will automatically access MCP tools when needed.

Features:
- Chat Protocol for ASI:One compatibility
- Payment Protocol for $1 USDC service fees
- Real-time product search via ASI:One + Bright Data MCP
- Price comparison and best deal finding
"""

import os
import json
import asyncio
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
AGENT_SEED = os.getenv("AGENT_SEED_PHRASE", "voicecart-agentverse-seed-treehacks-2026")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8001"))
AGENTVERSE_KEY = os.getenv("ILABS_AGENTVERSE_API_KEY", "")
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

# =============================================================================
# Create Agent with EXPLICIT NAME
# =============================================================================

agent = Agent(
    name=AGENT_NAME,  # Explicitly set to "VoiceCart"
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
# ASI:One LLM Integration with MCP Tools
# =============================================================================

async def search_with_asi_one(user_message: str, sender: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Use ASI:One LLM with Bright Data MCP tools to search for products.
    
    How this works:
    1. We send user message to ASI:One LLM
    2. ASI:One has access to Bright Data MCP tools (if connected)
    3. ASI:One decides which tools to call based on the query
    4. ASI:One returns a response with real product data
    
    Returns: (response_text, best_deal_dict or None)
    """
    if not asi_client:
        return (
            "⚠️ VoiceCart requires ASI:One API configuration. "
            "Please set ASI_API_KEY environment variable to enable real-time product search.",
            None
        )
    
    # Get or initialize conversation history for this user
    if sender not in conversation_history:
        conversation_history[sender] = []
    
    # Build messages with system prompt
    messages = [
        {
            "role": "system",
            "content": """You are VoiceCart, a fast and helpful voice-first shopping agent.

YOUR MISSION:
Help users find and order products across DoorDash, Walmart, Amazon, and other platforms using REAL-TIME data from your Bright Data MCP tools.

YOUR MCP TOOLS:
- web_data_amazon_product_search: Search Amazon products with real prices
- web_data_walmart_product_search: Search Walmart products with real prices  
- scrape_as_markdown: Scrape DoorDash and other sites for restaurant/food data
- search_engine: Google search for finding stores and products

SEARCH STRATEGY:
1. For FOOD queries (ramen, pizza, coffee, burrito, etc.):
   - Use scrape_as_markdown on DoorDash URLs
   - Also search Walmart for grocery alternatives
   
2. For ELECTRONICS & PRODUCTS (headphones, laptop, etc.):
   - Use web_data_amazon_product_search
   - Use web_data_walmart_product_search
   - Compare prices across both
   
3. For GROCERIES (milk, eggs, etc.):
   - Use web_data_walmart_product_search primarily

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
- ALWAYS use your MCP tools to get real data - never make up prices
- If tools aren't available, tell the user to connect Bright Data MCP at asi1.ai/settings/mcp
- Compare prices when multiple results exist
- Highlight the cheapest option as "best deal"
- End with clear call-to-action

SERVICE INFO:
- Orders require $1 USDC service fee
- Mention this when user wants to place an order"""
        }
    ]
    
    # Add conversation history (last 5 messages)
    messages.extend(conversation_history[sender][-5:])
    
    # Add current user message
    messages.append({"role": "user", "content": user_message})
    
    try:
        # Call ASI:One - it will automatically use MCP tools if available
        response = asi_client.chat.completions.create(
            model="asi1",
            messages=messages,
            max_tokens=400,
            temperature=0.7,
        )
        
        assistant_message = response.choices[0].message
        response_text = assistant_message.content
        
        # Update conversation history
        conversation_history[sender].append({"role": "user", "content": user_message})
        conversation_history[sender].append({"role": "assistant", "content": response_text})
        
        # Parse product information from response
        best_deal = parse_best_deal_from_response(response_text)
        
        return response_text, best_deal
        
    except Exception as e:
        error_msg = str(e)
        print(f"❌ ASI:One API error: {error_msg}")
        
        # Provide helpful error messages
        if "api_key" in error_msg.lower() or "unauthorized" in error_msg.lower():
            return (
                "⚠️ ASI:One API key is invalid. Please check your ASI_API_KEY environment variable and redeploy.",
                None
            )
        elif "rate" in error_msg.lower() or "limit" in error_msg.lower():
            return (
                "⚠️ Rate limit reached. Please try again in a moment.",
                None
            )
        else:
            return (
                f"⚠️ Search temporarily unavailable. Error: {error_msg[:100]}. "
                f"Please ensure Bright Data MCP is connected at https://asi1.ai/settings/mcp",
                None
            )


def parse_best_deal_from_response(response_text: str) -> Optional[Dict[str, Any]]:
    """
    Parse product information from ASI:One response text.
    
    Looks for patterns like:
    - "Sony WH-1000XM5 on Amazon for $348.00"
    - "Tonkotsu Ramen from Marufuku on DoorDash for $13.50"
    """
    import re
    
    # Look for price patterns: $XX.XX
    price_matches = re.findall(r'\$(\d+\.?\d{0,2})', response_text)
    if not price_matches:
        return None
    
    # Look for platform keywords
    platforms = ['Amazon', 'Walmart', 'DoorDash', 'Instacart', 'Target']
    found_platform = None
    for platform in platforms:
        if platform in response_text:
            found_platform = platform
            break
    
    if not found_platform or not price_matches:
        return None
    
    # Extract the first price (usually the best deal)
    best_price = float(price_matches[0])
    
    # Try to extract product name (text before " on [Platform]")
    product_pattern = r'([^.!?]*?)\s+(?:on|from)\s+' + found_platform
    product_match = re.search(product_pattern, response_text)
    product_name = product_match.group(1).strip() if product_match else "Selected item"
    
    # Clean up product name
    product_name = product_name.replace("Best deal:", "").replace("Found:", "").strip()
    if product_name.startswith(":"):
        product_name = product_name[1:].strip()
    
    # Try to extract ETA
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
    """
    Generate a response to the user's message.
    Returns: (response_text, best_deal or None)
    """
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
            return (
                "I don't have a pending order for you. What would you like me to find?",
                None
            )
    
    # Handle help/greeting (short messages only)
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
    
    # Use ASI:One with MCP tools for all other queries
    return await search_with_asi_one(message, sender)


# =============================================================================
# Chat Protocol Handlers
# =============================================================================

@chat_protocol.on_message(ChatMessage)
async def handle_chat(ctx: Context, sender: str, msg: ChatMessage):
    """Handle incoming chat messages from ASI:One or other agents."""
    ctx.logger.info(f"📨 Received message from {sender}")
    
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
    ctx.logger.info(f"💬 User: {user_text[:100]}...")
    
    # Generate response using ASI:One with MCP tools
    response_text, best_deal = await generate_response(user_text, sender)
    
    ctx.logger.info(f"🤖 Response: {response_text[:100]}...")
    
    # Store pending order if we found a product
    if best_deal and best_deal.get("price", 0) > 0:
        order_ref = str(uuid4())[:8]
        pending_orders[sender] = {
            "reference": order_ref,
            "product": best_deal,
            "timestamp": datetime.now().isoformat(),
        }
        ctx.logger.info(f"💾 Stored pending order {order_ref}: {best_deal.get('name')} - ${best_deal.get('price')}")
    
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
    """Handle payment commitment - user agreed to pay service fee."""
    ctx.logger.info(f"💳 Payment committed by {sender}: {msg.transaction_id}")
    
    # Complete the payment
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    
    # Process the order
    if sender in pending_orders:
        order = pending_orders[sender]
        product = order.get("product", {})
        
        ctx.logger.info(f"🎉 Order placed: {product.get('name')} from {product.get('platform')}")
        
        # Build confirmation message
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
        
        # Clean up
        del pending_orders[sender]
        if sender in conversation_history:
            del conversation_history[sender]
    else:
        ctx.logger.warning(f"⚠️ No pending order found for {sender}")


@payment_protocol.on_message(RejectPayment)
async def handle_payment_reject(ctx: Context, sender: str, msg: RejectPayment):
    """Handle payment rejection."""
    ctx.logger.warning(f"❌ Payment rejected by {sender}: {msg.reason}")
    
    # Notify user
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
    
    # Clean up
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
║              Powered by ASI:One + Bright Data MCP                 ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
    """)
    
    ctx.logger.info("🚀 VoiceCart Agent starting...")
    ctx.logger.info(f"📛 Agent name: {ctx.agent.name}")
    ctx.logger.info(f"🏠 Agent address: {ctx.agent.address}")
    ctx.logger.info(f"🔌 Port: {AGENT_PORT}")
    ctx.logger.info(f"💰 Service fee: ${SERVICE_FEE} {SERVICE_CURRENCY}")
    ctx.logger.info("")
    
    # Verify agent name
    if ctx.agent.name != "VoiceCart":
        ctx.logger.error(f"⚠️ WARNING: Agent name is '{ctx.agent.name}' but should be 'VoiceCart'!")
        ctx.logger.error("   This might cause issues with Agentverse registration.")
        ctx.logger.error("   Check AGENT_SEED_PHRASE environment variable.")
    
    # Log configuration status
    ctx.logger.info("📋 Configuration Status:")
    
    if ASI_API_KEY:
        ctx.logger.info("   ✅ ASI:One API: Configured")
        ctx.logger.info("      → Verify Bright Data MCP is connected at https://asi1.ai/settings/mcp")
    else:
        ctx.logger.error("   ❌ ASI:One API: NOT CONFIGURED")
        ctx.logger.error("      → Set ASI_API_KEY environment variable immediately!")
    
    if AGENTVERSE_KEY:
        ctx.logger.info("   ✅ Agentverse API: Configured")
    else:
        ctx.logger.error("   ❌ Agentverse API: NOT CONFIGURED")
        ctx.logger.error("      → Set ILABS_AGENTVERSE_API_KEY environment variable")
    
    ctx.logger.info("")
    
    # Register with Agentverse - FORCE NAME TO VOICECART
    if AGENTVERSE_KEY and AGENT_SEED:
        try:
            ctx.logger.info("📡 Registering with Agentverse...")
            
            register_chat_agent(
                "VoiceCart",  # Force the name here
                agent._endpoints[0].url if agent._endpoints else f"http://localhost:{AGENT_PORT}",
                active=True,
                credentials=RegistrationRequestCredentials(
                    agentverse_api_key=AGENTVERSE_KEY,
                    agent_seed_phrase=AGENT_SEED,
                ),
                readme=README,
                description="VoiceCart - Voice-first shopping agent with real-time product search via ASI:One and Bright Data MCP. Find best deals across DoorDash, Walmart, Amazon. Built for TreeHacks 2026."
            )
            ctx.logger.info("✅ Registered with Agentverse as 'VoiceCart'!")
        except Exception as e:
            ctx.logger.error(f"❌ Agentverse registration failed: {e}")
            ctx.logger.error("   Agent will still work but won't be discoverable on Agentverse")
    else:
        ctx.logger.warning("⚠️ Missing AGENTVERSE_KEY or AGENT_SEED - skipping registration")
    
    ctx.logger.info("")
    ctx.logger.info("=" * 70)
    ctx.logger.info("🎉 VoiceCart is LIVE!")
    ctx.logger.info("=" * 70)
    ctx.logger.info("")
    ctx.logger.info("🌐 Chat Interface: https://asi1.ai/chat")
    ctx.logger.info(f"🔑 Agent Address: {ctx.agent.address}")
    ctx.logger.info("")
    ctx.logger.info("📝 Pre-Flight Checklist:")
    ctx.logger.info(f"   {'✅' if ASI_API_KEY else '❌'} 1. ASI:One API key configured")
    ctx.logger.info("   ⚠️  2. Bright Data MCP connected (verify at asi1.ai/settings/mcp)")
    ctx.logger.info(f"   {'✅' if AGENTVERSE_KEY else '❌'} 3. Agentverse API key configured")
    ctx.logger.info(f"   {'✅' if ctx.agent.name == 'VoiceCart' else '❌'} 4. Agent name is 'VoiceCart'")
    ctx.logger.info("")
    ctx.logger.info("🧪 Test queries to try:")
    ctx.logger.info("   - 'Find wireless headphones under $100'")
    ctx.logger.info("   - 'I want ramen near Stanford'")
    ctx.logger.info("   - 'Compare Red Bull prices'")
    ctx.logger.info("")

agent.include(chat_protocol, publish_manifest=True)
agent.include(payment_protocol, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
