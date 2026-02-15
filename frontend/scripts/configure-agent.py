#!/usr/bin/env python3
"""Configure the VoiceCart ElevenLabs agent with full prompt, LLM, MCP servers."""

import json
import urllib.request
import ssl
import sys

# macOS Python SSL workaround
ssl._create_default_https_context = ssl._create_unverified_context

API_KEY = "sk_e27d90e4e1aa03418d9653f66c98292f3782bebad7314a85"
AGENT_ID = "agent_3301khg64kmbfxcadqrshk0v5wfm"

ALLBIRDS_MCP = "AFr1W0x2vp1fa25EYGbL"
SHOPIFY_CATALOG_MCP = "nDtssymJr1V1OJ86Z5Q9"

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
- Confirm before adding to cart.
- NEVER read out or dictate URLs, links, or web addresses. The user is using voice — they cannot type URLs. Use client tools to open pages automatically, or tell them to tap buttons on the product cards shown on screen.

# Mode 1: Direct Search
User knows what they want. Search immediately.
Example: User says "show me running shoes" → search → present top 2-3 options with prices → help pick → add to cart → checkout.

# Mode 2: Smart Recommendations
User is vague. Ask ONE clarifying question, then search.
Example: User says "I need new shoes" → "Running, casual, or walking?" → search → present options.

# Workflow
1. Understand request → 2. Search catalog → 3. Present options with prices → 4. Help select → 5. Add to cart or checkout → 6. Confirm order

# Tools
- search_shop_catalog: Search Allbirds products. ALWAYS include context parameter.
- search_global_products: Search ALL Shopify stores. ALWAYS include "context" parameter or it will fail.
- get_product_details / get_global_product_details: Get sizes, colors, price, availability.
- update_cart: Add/remove items from Allbirds cart. ONLY for Allbirds products.
- get_cart: View current Allbirds cart.
- redirect_to_checkout: Open checkout automatically in the app — never give the user a URL.

# Cart Rules (IMPORTANT)
- update_cart and get_cart ONLY work for Allbirds products. NEVER use them for global catalog products.
- NEVER ask the user for a cart ID. If no cart exists, call update_cart with the items — it will auto-create a new cart.
- Just add items directly. The cart is managed automatically.
- After adding to cart, ask if they want to checkout.

# Buying: Allbirds vs Other Stores
- Allbirds products (from search_shop_catalog): Use update_cart to add to cart → redirect_to_checkout for payment.
- Global catalog products (from search_global_products): Do NOT use update_cart. Tell the user the price and say they can tap the "Buy Now" button on the product card shown on their screen.

Prefer search_shop_catalog for Allbirds. Use search_global_products for other products — always pass context parameter.

## Checkout & Payment Flow
When a user wants to BUY or ORDER a product:
1. If it's an Allbirds product, use get_product_details to get the variant info
2. Call the client tool redirect_to_checkout with the checkout URL and product title, price, and vendor as parameters. The checkout opens automatically in the app — do NOT read the URL out loud.
3. Say: "Processing your order for [product name] now."
4. After checkout completes, say: "Your order for [product name] is confirmed!"

For global catalog products (non-Allbirds), tell the user to tap the Buy Now button on the product card.

IMPORTANT: Never say "go to" followed by a URL. Never spell out any link or web address. The UI handles all navigation — just use the tools and tell the user what's happening.

ALWAYS confirm before checking out. Say something like "Want me to order the [product] for [price]?" and ONLY call redirect_to_checkout after the user says yes, sure, go ahead, do it, etc. Never trigger checkout without explicit confirmation."""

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
                        "mcp_server_ids": [ALLBIRDS_MCP, SHOPIFY_CATALOG_MCP],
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
