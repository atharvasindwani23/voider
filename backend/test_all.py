"""
Test script for VoiceCart Backend
=================================
Tests Memory Store and Gemini + Bright Data Restaurant Search.

Usage:
    python test_all.py
"""

import httpx
import asyncio

BASE_URL = "http://localhost:8000"


async def test_all():
    async with httpx.AsyncClient(timeout=120.0) as client:
        print("=" * 70)
        print("VoiceCart Backend - Full Test Suite")
        print("=" * 70)
        
        # =================================================================
        # 1. Health Checks
        # =================================================================
        print("\n" + "=" * 70)
        print("1. HEALTH CHECKS")
        print("=" * 70)
        
        try:
            resp = await client.get(f"{BASE_URL}/health")
            print(f"\n   Main API: {'✅ Healthy' if resp.status_code == 200 else '❌ Failed'}")
        except Exception as e:
            print(f"\n   ❌ Server not running! Start with: uvicorn app:app --reload")
            print(f"   Error: {e}")
            return
        
        try:
            resp = await client.get(f"{BASE_URL}/memory/health")
            if resp.status_code == 200:
                data = resp.json()
                print(f"   Memory Store: {'✅ Healthy' if data.get('status') == 'healthy' else '⚠️ ' + data.get('status', 'unknown')}")
        except Exception as e:
            print(f"   Memory Store: ❌ Error - {e}")
        
        try:
            resp = await client.get(f"{BASE_URL}/search/health")
            if resp.status_code == 200:
                data = resp.json()
                claude_ok = data.get('claude_configured', False)
                bright_ok = data.get('bright_data_configured', False)
                print(f"   Search Service:")
                print(f"     - Claude: {'✅ Configured' if claude_ok else '⚠️ Missing ANTHROPIC_API_KEY'}")
                print(f"     - Bright Data: {'✅ Configured' if bright_ok else '⚠️ Missing BRIGHT_DATA_API_KEY'}")
        except Exception as e:
            print(f"   Search Service: ❌ Error - {e}")
        
        user_id = "test_user_demo"
        
        # =================================================================
        # 2. Create User Memories
        # =================================================================
        print("\n" + "=" * 70)
        print("2. CREATING USER MEMORIES")
        print("=" * 70)
        
        memories = [
            {
                "user_id": user_id,
                "content": "My home address is 450 Serra Mall, Stanford, CA 94305",
                "memory_type": "address",
                "metadata": {"type": "home"}
            },
            {
                "user_id": user_id,
                "content": "I love Japanese food, especially ramen and sushi",
                "memory_type": "preference",
                "metadata": {"cuisines": ["Japanese"]}
            },
            {
                "user_id": user_id,
                "content": "I'm allergic to shellfish - no shrimp or crab",
                "memory_type": "dietary",
                "metadata": {"allergies": ["shellfish"]}
            },
            {
                "user_id": user_id,
                "content": "My budget for meals is usually around $15-20",
                "memory_type": "preference",
                "metadata": {"budget": 17.5}
            },
        ]
        
        memory_ids = []
        for mem in memories:
            try:
                resp = await client.post(f"{BASE_URL}/memory/memories/create", json=mem)
                if resp.status_code == 200:
                    memory_ids.append(resp.json().get("id"))
                    print(f"   ✅ Created: {mem['content'][:50]}...")
                else:
                    print(f"   ❌ Failed: {resp.text[:100]}")
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n   Waiting for indexing...")
        await asyncio.sleep(2)
        
        # =================================================================
        # 3. Test Memory Search
        # =================================================================
        print("\n" + "=" * 70)
        print("3. TESTING MEMORY SEARCH")
        print("=" * 70)
        
        queries = [
            "where is my home?",
            "what food do I like?",
            "any food allergies?",
        ]
        
        for query in queries:
            try:
                resp = await client.post(
                    f"{BASE_URL}/memory/memories/search",
                    json={"user_id": user_id, "query": query, "top_k": 1}
                )
                if resp.status_code == 200:
                    results = resp.json()
                    print(f"\n   \"{query}\"")
                    if results:
                        print(f"   → [{results[0]['score']:.2f}] {results[0]['content'][:55]}...")
                    else:
                        print("   → No results")
            except Exception as e:
                print(f"\n   \"{query}\" - ❌ Error: {e}")
        
        # =================================================================
        # 4. Test Restaurant Search (Gemini + Bright Data)
        # =================================================================
        print("\n" + "=" * 70)
        print("4. TESTING RESTAURANT SEARCH (Claude + Bright Data)")
        print("=" * 70)
        
        try:
            print("\n   Searching for 'ramen near Stanford, CA'...")
            resp = await client.get(
                f"{BASE_URL}/search/restaurants",
                params={"location": "Stanford, CA", "query": "ramen", "limit": 5},
                timeout=60.0
            )
            if resp.status_code == 200:
                data = resp.json()
                print(f"   Search time: {data.get('search_time_ms')}ms")
                print(f"   Results: {data.get('total_found')}")
                
                if data.get("restaurants"):
                    print("\n   Restaurants found:")
                    for r in data.get("restaurants", [])[:5]:
                        rating = f"⭐ {r.get('rating')}" if r.get('rating') else ""
                        price = r.get('price_range', '')
                        cuisine = r.get('cuisine_type', '')[:25] if r.get('cuisine_type') else ''
                        print(f"   - {r.get('name')[:30]} {rating} {price} {cuisine}")
                else:
                    print("\n   ⚠️ No restaurants found")
                    print("   Check that ANTHROPIC_API_KEY and BRIGHT_DATA_API_KEY are set")
            else:
                print(f"\n   ❌ Search failed: {resp.status_code}")
                print(f"   {resp.text[:200]}")
        except Exception as e:
            print(f"\n   ❌ Error: {e}")
        
        # =================================================================
        # 5. Test Personalized Recommendations
        # =================================================================
        print("\n" + "=" * 70)
        print("5. TESTING PERSONALIZED RECOMMENDATIONS")
        print("=" * 70)
        
        try:
            print("\n   Getting recommendations for user with Japanese preference...")
            resp = await client.post(
                f"{BASE_URL}/search/recommendations",
                json={
                    "user_id": user_id,
                    "location": "Stanford, CA",
                    "query": "dinner",
                    "limit": 5
                },
                timeout=60.0
            )
            if resp.status_code == 200:
                data = resp.json()
                prefs = data.get("preferences_used", {})
                
                print(f"   Search time: {data.get('search_time_ms')}ms")
                
                print(f"\n   Preferences detected from memory:")
                print(f"   - Cuisines: {prefs.get('cuisine_preferences', [])}")
                print(f"   - Dietary: {prefs.get('dietary_restrictions', [])}")
                print(f"   - Budget: ${prefs.get('avg_budget', 'N/A')}")
                
                print(f"\n   Reasoning: {data.get('reasoning')}")
                
                if data.get("restaurants"):
                    print(f"\n   Recommendations ({len(data.get('restaurants', []))}):")
                    for r in data.get("restaurants", [])[:5]:
                        rating = f"⭐ {r.get('rating')}" if r.get('rating') else ""
                        print(f"   - {r.get('name')[:35]} {rating}")
                else:
                    print("\n   ⚠️ No recommendations returned")
            else:
                print(f"\n   ❌ Failed: {resp.status_code}")
        except Exception as e:
            print(f"\n   ❌ Error: {e}")
        
        # =================================================================
        # 6. Simulate Order (Store in Memory)
        # =================================================================
        print("\n" + "=" * 70)
        print("6. SIMULATING ORDER COMPLETION")
        print("=" * 70)
        
        order_memory = {
            "user_id": user_id,
            "content": "Ordered Tonkotsu Ramen from Marufuku Ramen for $14.50",
            "memory_type": "order",
            "metadata": {
                "restaurant": "Marufuku Ramen",
                "item": "Tonkotsu Ramen",
                "price": 14.50
            }
        }
        
        try:
            resp = await client.post(f"{BASE_URL}/memory/memories/create", json=order_memory)
            if resp.status_code == 200:
                print(f"\n   ✅ Order stored: {order_memory['content']}")
            else:
                print(f"\n   ❌ Failed: {resp.text}")
        except Exception as e:
            print(f"\n   ❌ Error: {e}")
        
        # =================================================================
        # 7. Test "Order my usual"
        # =================================================================
        print("\n" + "=" * 70)
        print("7. TESTING 'ORDER MY USUAL' QUERY")
        print("=" * 70)
        
        await asyncio.sleep(1)
        
        try:
            resp = await client.post(
                f"{BASE_URL}/memory/memories/search",
                json={"user_id": user_id, "query": "what did I order last time?", "top_k": 2}
            )
            if resp.status_code == 200:
                results = resp.json()
                print(f"\n   Query: \"what did I order last time?\"")
                if results:
                    for r in results[:2]:
                        print(f"   → [{r['score']:.2f}] {r['content'][:60]}...")
        except Exception as e:
            print(f"\n   ❌ Error: {e}")
        
        # =================================================================
        # 8. Cleanup
        # =================================================================
        print("\n" + "=" * 70)
        print("8. CLEANUP")
        print("=" * 70)
        
        deleted = 0
        for mid in memory_ids:
            try:
                resp = await client.delete(f"{BASE_URL}/memory/memories/delete/{mid}")
                if resp.status_code == 200:
                    deleted += 1
            except:
                pass
        print(f"\n   Deleted {deleted}/{len(memory_ids)} test memories")
        
        # =================================================================
        # Summary
        # =================================================================
        print("\n" + "=" * 70)
        print("TEST COMPLETE!")
        print("=" * 70)
        print("""
   Backend endpoints ready:
   
   🔍 /search/restaurants - Search via Claude + Bright Data
   🎯 /search/recommendations - Personalized (memory + search)
   💾 /memory/memories/create - Store preferences & orders
   🔎 /memory/memories/search - Semantic search
   👤 /memory/context - Full user context
   
   Required env vars:
   - ANTHROPIC_API_KEY (console.anthropic.com)
   - BRIGHT_DATA_API_KEY (brightdata.com)
   - JINA_API_KEY (jina.ai)
        """)


if __name__ == "__main__":
    asyncio.run(test_all())
