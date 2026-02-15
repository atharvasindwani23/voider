import os
import json
import asyncio
import logging
from dotenv import load_dotenv
from anthropic import Anthropic
from langchain_mcp_adapters.client import MultiServerMCPClient

# ============================================================
# CONFIG
# ============================================================

load_dotenv()

BRIGHTDATA_TOKEN = os.getenv("BRIGHTDATA_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

if not BRIGHTDATA_TOKEN:
    raise ValueError("Missing BRIGHTDATA_TOKEN")

if not ANTHROPIC_API_KEY:
    raise ValueError("Missing ANTHROPIC_API_KEY")

# Suppress MCP progress validation spam
logging.getLogger().setLevel(logging.ERROR)

MCP_URL = (
    f"https://mcp.brightdata.com/sse?"
    f"token={BRIGHTDATA_TOKEN}&groups=advanced_scraping,ecommerce"
)

anthropic_client = Anthropic(api_key=ANTHROPIC_API_KEY)

TIMEOUT = 45  # seconds per tool


# ============================================================
# CLAUDE COMPARISON
# ============================================================

def claude_compare(query, data):

    prompt = f"""
User query: {query}

You are a smart ecommerce comparison assistant.

1. Compare products across platforms.
2. Identify best price.
3. Consider availability.
4. Recommend best overall option.
5. Be concise but informative.

Marketplace Data:
{json.dumps(data, indent=2)}
"""

    response = anthropic_client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}]
    )

    return response.content[0].text


# ============================================================
# SAFE TOOL WRAPPER (45s timeout)
# ============================================================

async def safe_tool_call(tool, payload, name):
    try:
        result = await asyncio.wait_for(
            tool.ainvoke(payload),
            timeout=TIMEOUT
        )
        return name, result
    except asyncio.TimeoutError:
        return name, {"error": "Timed out after 45 seconds"}
    except Exception as e:
        return name, {"error": str(e)}


# ============================================================
# MAIN AGENT
# ============================================================

async def main():

    user_query = input("🛒 What do you want? ")

    client = MultiServerMCPClient(
        {
            "brightdata": {
                "transport": "sse",
                "url": MCP_URL,
            }
        }
    )

    print("🔗 Connecting to Bright Data...")
    tools = await client.get_tools()
    tool_map = {tool.name: tool for tool in tools}

    print(f"✅ Loaded {len(tool_map)} tools\n")

    tasks = []

    # -------------------------------------------------------
    # AMAZON
    # -------------------------------------------------------

    if "web_data_amazon_product_search" in tool_map:
        tasks.append(
            safe_tool_call(
                tool_map["web_data_amazon_product_search"],
                {
                    "keyword": user_query,
                    "url": "https://www.amazon.com"
                },
                "amazon"
            )
        )

    # -------------------------------------------------------
    # WALMART via Google SERP
    # -------------------------------------------------------

    if "search_engine" in tool_map:
        tasks.append(
            safe_tool_call(
                tool_map["search_engine"],
                {
                    "engine": "google",
                    "query": f"{user_query} site:walmart.com",
                    "num_results": 5
                },
                "walmart_search"
            )
        )

        tasks.append(
            safe_tool_call(
                tool_map["search_engine"],
                {
                    "engine": "google",
                    "query": f"{user_query} site:ebay.com",
                    "num_results": 5
                },
                "ebay_search"
            )
        )

    # -------------------------------------------------------
    # DOORDASH
    # -------------------------------------------------------

    if "scrape_as_markdown" in tool_map:
        tasks.append(
            safe_tool_call(
                tool_map["scrape_as_markdown"],
                {
                    "url": f"https://www.doordash.com/search/store/{user_query}/"
                },
                "doordash"
            )
        )

    print("🚀 Running marketplace queries in parallel...\n")

    results_list = await asyncio.gather(*tasks)

    results = {name: data for name, data in results_list}
    from pprint import pprint
    pprint(results, indent=4)
    # -------------------------------------------------------
    # CLAUDE COMPARISON
    # -------------------------------------------------------

    print("🧠 Asking Claude to compare results...\n")

    summary = claude_compare(user_query, results)

    print("\n====================================")
    print("🛍️ AI SHOPPING RECOMMENDATION")
    print("====================================\n")
    print(summary)

    with open("comparison_results.json", "w") as f:
        json.dump(results, f, indent=2)

    print("\n💾 Raw marketplace data saved to comparison_results.json")


if __name__ == "__main__":
    asyncio.run(main())
