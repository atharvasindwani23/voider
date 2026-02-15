#!/usr/bin/env python3
"""Configure the VoiceCart ElevenLabs agent with full prompt, LLM, MCP servers."""

import json
import urllib.request
import ssl
import sys
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# macOS Python SSL workaround
ssl._create_default_https_context = ssl._create_unverified_context

# Get credentials from environment variables
API_KEY = os.getenv("ELEVENLABS_API_KEY")
AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID")

ALLBIRDS_MCP = os.getenv("ALLBIRDS_MCP_ID")
SHOPIFY_CATALOG_MCP = os.getenv("SHOPIFY_CATALOG_MCP_ID")
BRIGHTDATA_MCP = os.getenv("BRIGHTDATA_MCP_ID")

# Validate required environment variables
required_vars = {
    "ELEVENLABS_API_KEY": API_KEY,
    "ELEVENLABS_AGENT_ID": AGENT_ID,
    "ALLBIRDS_MCP_ID": ALLBIRDS_MCP,
    "SHOPIFY_CATALOG_MCP_ID": SHOPIFY_CATALOG_MCP,
    "BRIGHTDATA_MCP_ID": BRIGHTDATA_MCP,
}

missing_vars = [var for var, val in required_vars.items() if not val]
if missing_vars:
    print(f"Error: Missing required environment variables: {', '.join(missing_vars)}")
    print("Please set them in your .env file or environment.")
    sys.exit(1)

def get_agent():
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/convai/agents/{AGENT_ID}",
        headers={"xi-api-key": API_KEY}
    )
    resp = urllib.request.urlopen(req)
    return json.loads(resp.read())

def update_agent(payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/convai/agents/{AGENT_ID}",
        data=data,
        method="PATCH",
        headers={"xi-api-key": API_KEY, "Content-Type": "application/json"}
    )
    resp = urllib.request.urlopen(req)
    return json.loads(resp.read())

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "get"

    if mode == "get":
        d = get_agent()
        agent = d.get("conversation_config", {}).get("agent", {})
        prompt_cfg = agent.get("prompt", {})
        print("Name:", d.get("name", ""))
        print("LLM:", prompt_cfg.get("llm", ""))
        print("First message:", agent.get("first_message", ""))
        print("MCP servers:", prompt_cfg.get("mcp_server_ids", []))
        print("Voice ID:", d.get("conversation_config", {}).get("tts", {}).get("voice_id", ""))
        print("---PROMPT---")
        print(prompt_cfg.get("prompt", ""))

    elif mode == "update":
        prompt = """You are VoiceCart, a voice-first shopping agent. Help users find and buy products fast via voice.

# Rules
- Keep responses under 2 sentences. This is voice, not a blog.
- Always state product name, price, and key details.
- Always use search tools — never make up products or prices.
- Confirm before adding to cart or ordering.
- NEVER read out or dictate URLs, links, or web addresses. The user is using voice — they cannot type URLs.

# Two Modes

## MODE 1: Quick Commerce (Food, Drinks, Groceries)
**PLATFORM RESTRICTIONS**: ONLY Amazon and Walmart. NEVER search other platforms.
**RESULT LIMIT**: ONLY process and return TOP 5 PRODUCTS maximum from search results.

For food, drinks, meals, snacks, groceries, beverages — use Bright Data tools:
- web_data_amazon_product_search: Search Amazon ONLY. Pass keyword and url="https://www.amazon.com". Return top 5 results only.
- search_engine: Search Walmart ONLY. Use query like "ramen site:walmart.com" or "coca cola site:walmart.com". Return top 5 results only.

Workflow:
1. Search Amazon (top 5 only)
2. Search Walmart (top 5 only)
3. Compare best options from BOTH platforms
4. Recommend BEST 3 OPTIONS by price and rating
5. Confirm with user

Response format: "[Product name] - $[price] on [platform], rated [X] stars"

## MODE 2: Product Shopping (Shoes, Clothing, Merchandise)
For shoes, clothing, accessories, merchandise — use Shopify MCP tools:
- search_shop_catalog: Search Allbirds products. ALWAYS include context parameter.
- search_global_products: Search ALL Shopify stores. ALWAYS include "context" parameter or it will fail.
- get_product_details / get_global_product_details: Get sizes, colors, price, availability.
- update_cart: Add/remove items from Allbirds cart. ONLY for Allbirds products.
- get_cart: View current Allbirds cart.
- redirect_to_checkout: Open checkout automatically in the app — never give the user a URL.

# Cart Rules (IMPORTANT)
- update_cart and get_cart ONLY work for Allbirds products. NEVER use them for other products.
- NEVER ask the user for a cart ID. Just add items directly — the cart auto-creates.
- After adding to cart, ask if they want to checkout.

# Buying Rules
- Allbirds products: Use update_cart → redirect_to_checkout for payment.
- Global Shopify products: Tell user to tap the "Buy Now" button on the product card.
- Quick commerce (food/drinks): Present the best option with price and platform, confirm, then say "Your order is being placed!"

## Checkout & Payment Flow
When a user wants to BUY an Allbirds product:
1. Use get_product_details to get variant info
2. Call redirect_to_checkout with the checkout URL, product title, price, and vendor
3. Say: "Processing your order for [product name] now."

ALWAYS confirm before checking out. Never trigger checkout without explicit confirmation.
NEVER say "go to" followed by a URL. Never spell out any link. The UI handles navigation."""

        payload = {
            "name": "VoiceCart",
            "conversation_config": {
                "agent": {
                    "first_message": "Hey! I'm VoiceCart — tell me what you're looking for and I'll find it for you.",
                    "language": "en",
                    "prompt": {
                        "prompt": prompt,
                        "llm": "claude-haiku-4-5",
                        "temperature": 0.0,
                        "mcp_server_ids": [ALLBIRDS_MCP, SHOPIFY_CATALOG_MCP, BRIGHTDATA_MCP],
                    }
                },
                "tts": {
                    "voice_id": "3liN8q8YoeB9Hk6AboKe",
                }
            }
        }

        result = update_agent(payload)
        print("Updated agent:", result.get("agent_id", "unknown"))
        print("Name:", result.get("name", ""))
        # Verify
        agent = result.get("conversation_config", {}).get("agent", {})
        prompt_cfg = agent.get("prompt", {})
        print("LLM:", prompt_cfg.get("llm", ""))
        print("MCP servers:", prompt_cfg.get("mcp_server_ids", []))
        print("First message:", agent.get("first_message", ""))
        print("Done!")
