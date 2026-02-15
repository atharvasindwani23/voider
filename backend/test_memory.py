"""
Test script for VoiceCart Memory Store
======================================
Run this after starting the server to test all endpoints.

Usage:
    python test_memory.py
"""

import httpx
import asyncio

BASE_URL = "http://localhost:8000"

async def test_memory_store():
    async with httpx.AsyncClient(timeout=30.0) as client:
        print("=" * 60)
        print("VoiceCart Memory Store - Test Suite")
        print("=" * 60)
        
        # 1. Health Check
        print("\n1. Testing Health Check...")
        try:
            resp = await client.get(f"{BASE_URL}/memory/health")
            if resp.status_code == 200:
                print(f"   ✅ Health check passed: {resp.json()['status']}")
            else:
                print(f"   ❌ Health check failed: {resp.text}")
                return
        except Exception as e:
            print(f"   ❌ Server not running? Error: {e}")
            print("\n   Make sure to start the server first:")
            print("   cd backend && uvicorn app:app --reload")
            return
        
        user_id = "test_user_123"
        
        # 2. Create Memories
        print("\n2. Creating test memories...")
        
        memories = [
            {
                "user_id": user_id,
                "content": "My home address is 123 Main Street, Palo Alto, CA 94301",
                "memory_type": "address",
                "metadata": {"type": "home", "verified": True}
            },
            {
                "user_id": user_id,
                "content": "I'm allergic to shellfish and peanuts",
                "memory_type": "dietary",
                "metadata": {"allergies": ["shellfish", "peanuts"]}
            },
            {
                "user_id": user_id,
                "content": "I prefer Asian food, especially ramen and sushi",
                "memory_type": "preference",
                "metadata": {"cuisines": ["Asian", "Japanese"]}
            },
            {
                "user_id": user_id,
                "content": "My usual budget for meals is around $15",
                "memory_type": "preference",
                "metadata": {"budget": 15.0}
            },
            {
                "user_id": user_id,
                "content": "I prefer DoorDash over Uber Eats for food delivery",
                "memory_type": "preference",
                "metadata": {"preferred_platform": "DoorDash"}
            },
        ]
        
        memory_ids = []
        for mem in memories:
            resp = await client.post(f"{BASE_URL}/memory/memories/create", json=mem)
            if resp.status_code == 200:
                memory_id = resp.json()["id"]
                memory_ids.append(memory_id)
                print(f"   ✅ Created: {mem['content'][:50]}...")
            else:
                print(f"   ❌ Failed: {resp.text}")
        
        # Wait for Elasticsearch to index
        print("\n   Waiting for indexing...")
        await asyncio.sleep(1)
        
        # 3. Semantic Search Tests
        print("\n3. Testing Semantic Search...")
        
        search_queries = [
            "where should I deliver the order?",
            "what food allergies do I have?",
            "what kind of food do I like?",
            "what's my budget for meals?",
            "which delivery app should I use?",
        ]
        
        for query in search_queries:
            resp = await client.post(
                f"{BASE_URL}/memory/memories/search",
                json={"user_id": user_id, "query": query, "top_k": 3}
            )
            if resp.status_code == 200:
                results = resp.json()
                print(f"\n   Query: \"{query}\"")
                if results:
                    for i, r in enumerate(results[:2], 1):
                        print(f"   {i}. [{r['score']:.3f}] {r['content'][:60]}...")
                else:
                    print("   No results found")
            else:
                print(f"   ❌ Search failed: {resp.text}")
        
        # 4. Create an Order
        print("\n\n4. Creating a test order...")
        
        order = {
            "user_id": user_id,
            "items": [
                {"name": "Tonkotsu Ramen", "quantity": 1, "price": 14.50, "restaurant": "Marufuku Ramen"},
                {"name": "Gyoza", "quantity": 1, "price": 8.00, "restaurant": "Marufuku Ramen"}
            ],
            "total": 22.50,
            "platform": "DoorDash",
            "restaurant": "Marufuku Ramen",
            "delivery_address": "123 Main Street, Palo Alto, CA 94301"
        }
        
        resp = await client.post(f"{BASE_URL}/memory/orders", json=order)
        if resp.status_code == 200:
            print(f"   ✅ Order created: {resp.json()['id']}")
        else:
            print(f"   ❌ Order failed: {resp.text}")
        
        # 5. Get User Context (Main Agent API)
        print("\n5. Testing User Context Retrieval (Main Agent API)...")
        
        test_queries = [
            "order 3 packs of Red Bull to my house",
            "I want some ramen for dinner",
            "order my usual",
        ]
        
        for query in test_queries:
            resp = await client.post(
                f"{BASE_URL}/memory/context",
                params={"user_id": user_id, "query": query}
            )
            if resp.status_code == 200:
                ctx = resp.json()
                print(f"\n   Query: \"{query}\"")
                print(f"   - Profile: {ctx['profile']['user_id'] if ctx['profile'] else 'None'}")
                print(f"   - Relevant memories: {len(ctx['relevant_memories'])}")
                print(f"   - Recent orders: {len(ctx['recent_orders'])}")
                print(f"   - Favorite items: {len(ctx['favorite_items'])}")
                
                if ctx['relevant_memories']:
                    print(f"   - Top memory: {ctx['relevant_memories'][0]['content'][:50]}...")
            else:
                print(f"   ❌ Context failed: {resp.text}")
        
        # 6. Update User Profile
        print("\n\n6. Updating user profile...")
        
        resp = await client.patch(
            f"{BASE_URL}/memory/users/{user_id}",
            json={
                "name": "Test User",
                "default_address": "123 Main Street, Palo Alto, CA 94301",
                "cuisine_preferences": ["Asian", "Mexican"],
                "dietary_restrictions": ["shellfish", "peanuts"],
                "avg_meal_budget": 15.0
            }
        )
        if resp.status_code == 200:
            profile = resp.json()
            print(f"   ✅ Profile updated: {profile['name']}")
        else:
            print(f"   ❌ Profile update failed: {resp.text}")
        
        # 7. Cleanup (optional)
        print("\n7. Cleanup...")
        for mid in memory_ids:
            resp = await client.delete(f"{BASE_URL}/memory/memories/delete/{mid}")
            if resp.status_code == 200:
                print(f"   ✅ Deleted memory: {mid[:20]}...")
        
        print("\n" + "=" * 60)
        print("All tests completed!")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_memory_store())
