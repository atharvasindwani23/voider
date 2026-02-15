"""
VoiceCart Memory Store - Elasticsearch + JINA Embeddings
=========================================================
A semantic memory store for user preferences, order history, and context retrieval.
Uses JINA embeddings for semantic search and Elasticsearch for vector storage.

Get your Jina AI API key for free: https://jina.ai/?sui=apikey
"""

import os
import json
import httpx
from datetime import datetime
from typing import Optional
from enum import Enum

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from elasticsearch import Elasticsearch, NotFoundError

# =============================================================================
# Configuration
# =============================================================================

JINA_API_KEY = os.getenv("JINA_API_KEY")
JINA_EMBEDDING_URL = "https://api.jina.ai/v1/embeddings"
JINA_MODEL = "jina-embeddings-v3"
EMBEDDING_DIMS = 1024  # jina-embeddings-v3 output dimensions

# Elasticsearch configuration
ES_HOST = os.getenv("ELASTICSEARCH_HOST", "http://localhost:9200")
ES_API_KEY = os.getenv("ELASTICSEARCH_API_KEY")
ES_INDEX_MEMORIES = "voicecart_memories"
ES_INDEX_ORDERS = "voicecart_orders"
ES_INDEX_USERS = "voicecart_users"

# =============================================================================
# Pydantic Models
# =============================================================================


class MemoryType(str, Enum):
    PREFERENCE = "preference"
    ORDER = "order"
    ADDRESS = "address"
    PAYMENT = "payment"
    DIETARY = "dietary"
    FAVORITE = "favorite"
    GENERAL = "general"
    LOCATION = "location"  # Browser geolocation data


class Memory(BaseModel):
    """A single memory entry for a user."""
    user_id: str
    content: str = Field(..., description="The memory content in natural language")
    memory_type: MemoryType = MemoryType.GENERAL
    metadata: dict = Field(default_factory=dict, description="Additional structured data")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class MemoryCreate(BaseModel):
    """Request model for creating a memory."""
    user_id: str
    content: str
    memory_type: MemoryType = MemoryType.GENERAL
    metadata: dict = Field(default_factory=dict)


class MemoryUpdate(BaseModel):
    """Request model for updating a memory."""
    content: Optional[str] = None
    memory_type: Optional[MemoryType] = None
    metadata: Optional[dict] = None


class OrderItem(BaseModel):
    """An item in an order."""
    name: str
    quantity: int = 1
    price: float
    restaurant: Optional[str] = None
    platform: Optional[str] = None  # DoorDash, Instacart, etc.


class Order(BaseModel):
    """A completed order."""
    user_id: str
    items: list[OrderItem]
    total: float
    platform: str
    restaurant: Optional[str] = None
    delivery_address: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UserProfile(BaseModel):
    """User profile with preferences."""
    user_id: str
    name: Optional[str] = None
    default_address: Optional[str] = None
    cuisine_preferences: list[str] = Field(default_factory=list)
    dietary_restrictions: list[str] = Field(default_factory=list)
    avg_meal_budget: Optional[float] = None
    price_sensitivity: str = "moderate"  # low, moderate, high
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class UserContext(BaseModel):
    """Context returned for agent decision making."""
    user_id: str
    profile: Optional[UserProfile] = None
    relevant_memories: list[dict] = Field(default_factory=list)
    recent_orders: list[dict] = Field(default_factory=list)
    favorite_items: list[dict] = Field(default_factory=list)


class SearchQuery(BaseModel):
    """Query for semantic search."""
    user_id: str
    query: str
    top_k: int = Field(default=5, ge=1, le=20)
    memory_types: Optional[list[MemoryType]] = None


class SearchResult(BaseModel):
    """A single search result."""
    memory_id: str
    content: str
    memory_type: MemoryType
    metadata: dict
    score: float
    created_at: datetime


# =============================================================================
# JINA Embeddings Client
# =============================================================================


class JinaEmbeddingClient:
    """
    Client for JINA Embeddings API.
    
    Uses jina-embeddings-v3: 570M parameter multilingual text embedding model
    with 1024-dimensional output. Optimized for retrieval, classification, 
    and text matching across 100+ languages.
    
    API Reference: https://jina.ai/embeddings/
    """
    
    def __init__(self, api_key: str = None, dimensions: int = EMBEDDING_DIMS):
        self.api_key = api_key or JINA_API_KEY
        if not self.api_key:
            raise ValueError(
                "JINA_API_KEY environment variable is required. "
                "Get your free API key at: https://jina.ai/?sui=apikey"
            )
        self.dimensions = dimensions
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def get_embedding(
        self, 
        text: str, 
        task: str = "retrieval.passage"
    ) -> list[float]:
        """
        Get embedding for a single text.
        
        Args:
            text: The text to embed
            task: The task type for optimization
                  - "retrieval.query": For user queries (searching)
                  - "retrieval.passage": For documents/memories at indexing time
                  - "text-matching": For similarity matching
                  - "classification": For text classification
                  - "separation": For clustering or reranking
        
        Returns:
            List of floats representing the embedding vector
        """
        embeddings = await self.get_embeddings([text], task=task)
        return embeddings[0]
    
    async def get_embeddings(
        self, 
        texts: list[str], 
        task: str = "retrieval.passage"
    ) -> list[list[float]]:
        """
        Get embeddings for multiple texts in a single batch.
        
        Args:
            texts: List of texts to embed
            task: The task type for optimization
        
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        request_body = {
            "model": JINA_MODEL,
            "input": texts,
            "task": task,
            "normalized": True,  # L2 normalized for cosine similarity in Elasticsearch
            "truncate": True,  # Auto-truncate texts exceeding max context length
        }
        
        # Only include dimensions if not using default (1024)
        # Supports Matryoshka representation: 256, 512, 768, 1024
        if self.dimensions != 1024:
            request_body["dimensions"] = self.dimensions
        
        try:
            response = await self.client.post(
                JINA_EMBEDDING_URL,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=request_body
            )
            
            if response.status_code == 401:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid JINA API key. Get your free key at: https://jina.ai/?sui=apikey"
                )
            elif response.status_code == 429:
                raise HTTPException(
                    status_code=429,
                    detail="JINA API rate limit exceeded. Please try again later."
                )
            elif response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"JINA API error: {response.text}"
                )
            
            data = response.json()
            return [item["embedding"] for item in data["data"]]
            
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="JINA API request timed out. Please try again."
            )
        except httpx.RequestError as e:
            raise HTTPException(
                status_code=503,
                detail=f"Failed to connect to JINA API: {str(e)}"
            )
    
    async def close(self):
        """Close the HTTP client connection."""
        await self.client.aclose()


# =============================================================================
# Elasticsearch Memory Store
# =============================================================================


class ElasticsearchMemoryStore:
    """
    Memory store using Elasticsearch with JINA embeddings.
    Provides semantic search for user context retrieval.
    """
    
    def __init__(
        self, 
        es_host: str = None,
        es_api_key: str = None,
        jina_api_key: str = None
    ):
        self.es_host = es_host or ES_HOST
        self.es_api_key = es_api_key or ES_API_KEY
        self.jina_api_key = jina_api_key or JINA_API_KEY

        # Initialize Elasticsearch client
        if self.es_api_key:
            self.es = Elasticsearch(
                hosts=[self.es_host],
                api_key=self.es_api_key,
            )
        else:
            self.es = Elasticsearch(hosts=[self.es_host])
        
        # Initialize JINA client
        self.jina = JinaEmbeddingClient(api_key=jina_api_key)
    
    async def initialize(self):
        """Create indices if they don't exist."""
        await self._create_memories_index()
        await self._create_orders_index()
        await self._create_users_index()
    
    async def _create_memories_index(self):
        """Create the memories index with dense vector mapping."""
        if not self.es.indices.exists(index=ES_INDEX_MEMORIES):
            self.es.indices.create(
                index=ES_INDEX_MEMORIES,
                mappings={
                    "properties": {
                        "user_id": {"type": "keyword"},
                        "content": {"type": "text"},
                        "memory_type": {"type": "keyword"},
                        "metadata": {"type": "object", "enabled": True},
                        "embedding": {
                            "type": "dense_vector",
                            "dims": EMBEDDING_DIMS,
                            "index": True,
                            "similarity": "cosine"
                        },
                        "created_at": {"type": "date"},
                        "updated_at": {"type": "date"},
                    }
                },
                settings={
                    "number_of_shards": 1,
                    "number_of_replicas": 0
                }
            )
    
    async def _create_orders_index(self):
        """Create the orders index."""
        if not self.es.indices.exists(index=ES_INDEX_ORDERS):
            self.es.indices.create(
                index=ES_INDEX_ORDERS,
                mappings={
                    "properties": {
                        "user_id": {"type": "keyword"},
                        "items": {
                            "type": "nested",
                            "properties": {
                                "name": {"type": "text"},
                                "quantity": {"type": "integer"},
                                "price": {"type": "float"},
                                "restaurant": {"type": "keyword"},
                                "platform": {"type": "keyword"}
                            }
                        },
                        "total": {"type": "float"},
                        "platform": {"type": "keyword"},
                        "restaurant": {"type": "keyword"},
                        "delivery_address": {"type": "text"},
                        "order_summary": {"type": "text"},
                        "embedding": {
                            "type": "dense_vector",
                            "dims": EMBEDDING_DIMS,
                            "index": True,
                            "similarity": "cosine"
                        },
                        "created_at": {"type": "date"},
                    }
                }
            )
    
    async def _create_users_index(self):
        """Create the users index."""
        if not self.es.indices.exists(index=ES_INDEX_USERS):
            self.es.indices.create(
                index=ES_INDEX_USERS,
                mappings={
                    "properties": {
                        "user_id": {"type": "keyword"},
                        "name": {"type": "text"},
                        "default_address": {"type": "text"},
                        "cuisine_preferences": {"type": "keyword"},
                        "dietary_restrictions": {"type": "keyword"},
                        "avg_meal_budget": {"type": "float"},
                        "price_sensitivity": {"type": "keyword"},
                        "created_at": {"type": "date"},
                        "updated_at": {"type": "date"},
                    }
                }
            )
    
    # =========================================================================
    # Memory Operations
    # =========================================================================
    
    async def store_memory(self, memory: MemoryCreate) -> str:
        """
        Store a new memory with its embedding.
        
        Example memories:
        - "My home address is 123 Main St, Palo Alto, CA 94301"
        - "I'm allergic to shellfish"
        - "I prefer Asian food under $15"
        """
        # Generate embedding for the memory content
        embedding = await self.jina.get_embedding(
            memory.content, 
            task="retrieval.passage"
        )
        
        doc = {
            "user_id": memory.user_id,
            "content": memory.content,
            "memory_type": memory.memory_type.value,
            "metadata": memory.metadata,
            "embedding": embedding,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }
        
        result = self.es.index(index=ES_INDEX_MEMORIES, document=doc)
        return result["_id"]
    
    async def get_memory(self, memory_id: str) -> dict:
        """Get a memory by ID."""
        try:
            result = self.es.get(index=ES_INDEX_MEMORIES, id=memory_id)
            return {
                "id": result["_id"],
                **result["_source"]
            }
        except NotFoundError:
            raise HTTPException(status_code=404, detail="Memory not found")
    
    async def update_memory(self, memory_id: str, update: MemoryUpdate) -> dict:
        """Update an existing memory."""
        updates = {}
        
        if update.content is not None:
            updates["content"] = update.content
            # Re-generate embedding for updated content
            updates["embedding"] = await self.jina.get_embedding(
                update.content,
                task="retrieval.passage"
            )
        
        if update.memory_type is not None:
            updates["memory_type"] = update.memory_type.value
        
        if update.metadata is not None:
            updates["metadata"] = update.metadata
        
        updates["updated_at"] = datetime.utcnow().isoformat()
        
        self.es.update(
            index=ES_INDEX_MEMORIES,
            id=memory_id,
            doc=updates
        )
        
        return await self.get_memory(memory_id)
    
    async def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory."""
        try:
            self.es.delete(index=ES_INDEX_MEMORIES, id=memory_id)
            return True
        except NotFoundError:
            return False
    
    async def search_memories(self, query: SearchQuery) -> list[SearchResult]:
        """
        Semantic search for relevant memories.
        
        This is the core function for context retrieval. When a user says
        "order 3 packs of xyz to my house", this function finds:
        - The user's home address
        - Their payment preferences
        - Past orders of similar items
        """
        # Generate query embedding optimized for retrieval
        query_embedding = await self.jina.get_embedding(
            query.query,
            task="retrieval.query"
        )
        
        # Build the kNN query
        knn_query = {
            "field": "embedding",
            "query_vector": query_embedding,
            "k": query.top_k,
            "num_candidates": query.top_k * 10,
        }
        
        # Add filters
        filters = [{"term": {"user_id": query.user_id}}]
        
        if query.memory_types:
            filters.append({
                "terms": {
                    "memory_type": [mt.value for mt in query.memory_types]
                }
            })
        
        if filters:
            knn_query["filter"] = {"bool": {"must": filters}}
        
        # Execute search
        result = self.es.search(
            index=ES_INDEX_MEMORIES,
            knn=knn_query,
            source=["content", "memory_type", "metadata", "created_at"]
        )
        
        # Parse results
        results = []
        for hit in result["hits"]["hits"]:
            results.append(SearchResult(
                memory_id=hit["_id"],
                content=hit["_source"]["content"],
                memory_type=MemoryType(hit["_source"]["memory_type"]),
                metadata=hit["_source"].get("metadata", {}),
                score=hit["_score"],
                created_at=hit["_source"]["created_at"]
            ))
        
        return results
    
    # =========================================================================
    # Order Operations
    # =========================================================================
    
    async def store_order(self, order: Order) -> str:
        """Store a completed order."""
        # Create a summary for embedding
        items_summary = ", ".join([
            f"{item.quantity}x {item.name}" for item in order.items
        ])
        order_summary = f"Ordered {items_summary} from {order.restaurant or order.platform}"
        
        embedding = await self.jina.get_embedding(
            order_summary,
            task="retrieval.passage"
        )
        
        doc = {
            "user_id": order.user_id,
            "items": [item.model_dump() for item in order.items],
            "total": order.total,
            "platform": order.platform,
            "restaurant": order.restaurant,
            "delivery_address": order.delivery_address,
            "order_summary": order_summary,
            "embedding": embedding,
            "created_at": order.created_at.isoformat(),
        }
        
        result = self.es.index(index=ES_INDEX_ORDERS, document=doc)
        
        # Also store as a memory for semantic search
        await self.store_memory(MemoryCreate(
            user_id=order.user_id,
            content=order_summary,
            memory_type=MemoryType.ORDER,
            metadata={
                "order_id": result["_id"],
                "total": order.total,
                "platform": order.platform,
                "restaurant": order.restaurant,
            }
        ))
        
        return result["_id"]
    
    async def get_recent_orders(
        self, 
        user_id: str, 
        limit: int = 10
    ) -> list[dict]:
        """Get recent orders for a user."""
        result = self.es.search(
            index=ES_INDEX_ORDERS,
            query={"term": {"user_id": user_id}},
            sort=[{"created_at": "desc"}],
            size=limit,
        )
        
        return [
            {"id": hit["_id"], **hit["_source"]}
            for hit in result["hits"]["hits"]
        ]
    
    async def get_favorite_items(self, user_id: str, limit: int = 5) -> list[dict]:
        """
        Get most frequently ordered items for a user.
        Uses aggregation to count item frequencies.
        """
        result = self.es.search(
            index=ES_INDEX_ORDERS,
            query={"term": {"user_id": user_id}},
            size=0,
            aggs={
                "items": {
                    "nested": {"path": "items"},
                    "aggs": {
                        "item_names": {
                            "terms": {
                                "field": "items.name.keyword",
                                "size": limit
                            },
                            "aggs": {
                                "avg_price": {"avg": {"field": "items.price"}},
                                "restaurant": {
                                    "terms": {
                                        "field": "items.restaurant",
                                        "size": 1
                                    }
                                }
                            }
                        }
                    }
                }
            }
        )
        
        favorites = []
        buckets = result.get("aggregations", {}).get("items", {}).get("item_names", {}).get("buckets", [])
        
        for bucket in buckets:
            restaurant_buckets = bucket.get("restaurant", {}).get("buckets", [])
            favorites.append({
                "name": bucket["key"],
                "frequency": bucket["doc_count"],
                "avg_price": bucket.get("avg_price", {}).get("value"),
                "restaurant": restaurant_buckets[0]["key"] if restaurant_buckets else None
            })
        
        return favorites
    
    # =========================================================================
    # User Profile Operations
    # =========================================================================
    
    async def get_or_create_user(self, user_id: str) -> UserProfile:
        """Get or create a user profile."""
        try:
            result = self.es.get(index=ES_INDEX_USERS, id=user_id)
            return UserProfile(**result["_source"])
        except NotFoundError:
            # Create new user
            profile = UserProfile(user_id=user_id)
            self.es.index(
                index=ES_INDEX_USERS,
                id=user_id,
                document=profile.model_dump()
            )
            return profile
    
    async def update_user_profile(
        self, 
        user_id: str, 
        updates: dict
    ) -> UserProfile:
        """Update user profile."""
        updates["updated_at"] = datetime.utcnow().isoformat()
        
        self.es.update(
            index=ES_INDEX_USERS,
            id=user_id,
            doc=updates,
            doc_as_upsert=True
        )
        
        return await self.get_or_create_user(user_id)
    
    # =========================================================================
    # Context Retrieval (Main API for Agent)
    # =========================================================================
    
    async def get_user_context(
        self,
        user_id: str,
        query: str,
        location: Optional[str] = None,
        time_of_day: Optional[str] = None,
    ) -> UserContext:
        """
        Get comprehensive user context for agent decision making.
        
        This is the main function called by the VoiceCart agent when
        processing user requests. It retrieves:
        1. User profile (address, preferences, dietary restrictions)
        2. Relevant memories based on the query
        3. Recent orders
        4. Favorite items
        
        Example:
            User says: "Order 3 packs of Red Bull to my house"
            
            This function returns:
            - User's home address from memories
            - Past Red Bull orders
            - Preferred delivery platform
            - Budget constraints
        """
        # Get user profile
        profile = await self.get_or_create_user(user_id)
        
        # Search for relevant memories
        search_results = await self.search_memories(SearchQuery(
            user_id=user_id,
            query=query,
            top_k=10
        ))
        
        # Get recent orders
        recent_orders = await self.get_recent_orders(user_id, limit=5)
        
        # Get favorite items
        favorites = await self.get_favorite_items(user_id, limit=5)
        
        return UserContext(
            user_id=user_id,
            profile=profile,
            relevant_memories=[
                {
                    "content": r.content,
                    "type": r.memory_type.value,
                    "metadata": r.metadata,
                    "score": r.score
                }
                for r in search_results
            ],
            recent_orders=recent_orders,
            favorite_items=favorites
        )
    
    async def close(self):
        """Close connections."""
        await self.jina.close()
        self.es.close()


# =============================================================================
# FastAPI Router
# =============================================================================

router = APIRouter(prefix="/memory", tags=["Memory Store"])

# Global store instance (initialized on startup)
_store: Optional[ElasticsearchMemoryStore] = None


async def get_store() -> ElasticsearchMemoryStore:
    """Dependency to get the memory store."""
    global _store
    if _store is None:
        raise HTTPException(
            status_code=503,
            detail="Memory service unavailable. JINA_API_KEY not configured."
        )
    return _store


@router.on_event("startup")
async def startup():
    """
    Initialize the memory store on startup.
    
    NOTE: This decorator on a router is deprecated and may not work as expected.
    The initialization is also called from app.py lifespan for reliability.
    """
    await initialize_memory_store()


@router.on_event("shutdown")
async def shutdown():
    """
    Close connections on shutdown.
    
    NOTE: This decorator on a router is deprecated and may not work as expected.
    The cleanup is also called from app.py lifespan for reliability.
    """
    await cleanup_memory_store()


async def initialize_memory_store():
    """Initialize the memory store. Called from app lifespan."""
    global _store
    if _store is not None:
        return  # Already initialized
    try:
        _store = ElasticsearchMemoryStore(jina_api_key=JINA_API_KEY)
        await _store.initialize()
        print("✅ Memory store initialized successfully")
    except ValueError as e:
        # Missing API key - memory features will be disabled
        print(f"⚠️  Memory store disabled: {e}")
        _store = None
    except Exception as e:
        # Other errors - log but don't crash
        print(f"⚠️  Memory store initialization failed: {e}")
        _store = None


async def cleanup_memory_store():
    """Cleanup the memory store. Called from app lifespan."""
    global _store
    if _store:
        await _store.close()
        _store = None


# -----------------------------------------------------------------------------
# Memory Endpoints
# -----------------------------------------------------------------------------

@router.post("/memories/create", response_model=dict)
async def create_memory(
    memory: MemoryCreate,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Store a new memory for a user.
    
    Examples:
    - {"user_id": "user123", "content": "My home address is 123 Main St, Palo Alto, CA", "memory_type": "address"}
    - {"user_id": "user123", "content": "I'm allergic to shellfish", "memory_type": "dietary"}
    - {"user_id": "user123", "content": "I prefer DoorDash over Uber Eats", "memory_type": "preference"}
    """
    memory_id = await store.store_memory(memory)
    return {"id": memory_id, "status": "created"}


@router.get("/memories/{memory_id}", response_model=dict)
async def get_memory(
    memory_id: str,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Get a specific memory by ID."""
    return await store.get_memory(memory_id)


@router.put("/memories/update/{memory_id}", response_model=dict)
async def update_memory(
    memory_id: str,
    update: MemoryUpdate,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Update an existing memory."""
    return await store.update_memory(memory_id, update)


@router.delete("/memories/delete/{memory_id}")
async def delete_memory(
    memory_id: str,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Delete a memory."""
    deleted = await store.delete_memory(memory_id)
    if deleted:
        return {"status": "deleted"}
    raise HTTPException(status_code=404, detail="Memory not found")


@router.post("/memories/search", response_model=list[SearchResult])
async def search_memories(
    query: SearchQuery,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Semantic search for relevant memories.
    
    Example:
    - {"user_id": "user123", "query": "where should I deliver the order?"}
      → Returns memories about user's address
    - {"user_id": "user123", "query": "what food restrictions do I have?"}
      → Returns dietary restriction memories
    """
    return await store.search_memories(query)


# -----------------------------------------------------------------------------
# Order Endpoints
# -----------------------------------------------------------------------------

@router.post("/orders", response_model=dict)
async def create_order(
    order: Order,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Store a completed order."""
    order_id = await store.store_order(order)
    return {"id": order_id, "status": "created"}


@router.get("/orders/{user_id}/recent", response_model=list[dict])
async def get_recent_orders(
    user_id: str,
    limit: int = 10,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Get recent orders for a user."""
    return await store.get_recent_orders(user_id, limit)


@router.get("/orders/{user_id}/favorites", response_model=list[dict])
async def get_favorite_items(
    user_id: str,
    limit: int = 5,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Get most frequently ordered items."""
    return await store.get_favorite_items(user_id, limit)


# -----------------------------------------------------------------------------
# User Profile Endpoints
# -----------------------------------------------------------------------------

@router.get("/users/{user_id}", response_model=UserProfile)
async def get_user_profile(
    user_id: str,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """Get or create a user profile."""
    return await store.get_or_create_user(user_id)


@router.patch("/users/{user_id}", response_model=UserProfile)
async def update_user_profile(
    user_id: str,
    updates: dict,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Update user profile.
    
    Example:
    - {"default_address": "456 Oak Ave, Stanford, CA"}
    - {"cuisine_preferences": ["Asian", "Mexican"], "avg_meal_budget": 15.0}
    """
    return await store.update_user_profile(user_id, updates)


# -----------------------------------------------------------------------------
# Context Retrieval (Main Agent API)
# -----------------------------------------------------------------------------

@router.post("/context", response_model=UserContext)
async def get_user_context(
    user_id: str,
    query: str,
    location: Optional[str] = None,
    time_of_day: Optional[str] = None,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Get comprehensive user context for agent decision making.
    
    This is the main endpoint called by the VoiceCart agent.
    
    Example request:
    - user_id: "user123"
    - query: "order 3 packs of Red Bull to my house"
    
    Returns user's address, preferences, past orders, and relevant memories.
    """
    return await store.get_user_context(
        user_id=user_id,
        query=query,
        location=location,
        time_of_day=time_of_day
    )


# -----------------------------------------------------------------------------
# Location Endpoints
# -----------------------------------------------------------------------------

class LocationData(BaseModel):
    """Browser geolocation data."""
    user_id: str
    latitude: float
    longitude: float
    accuracy: Optional[float] = None
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    formatted_address: Optional[str] = None


@router.post("/location", response_model=dict)
async def store_or_update_location(
    location: LocationData,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Store or update user's browser location.
    
    This endpoint is called when:
    1. User grants location permission for the first time
    2. User's location changes significantly
    
    The location is stored as a memory with type LOCATION for semantic search,
    and also updates the user profile's default location metadata.
    """
    # Build location content string for semantic search - prioritize city name
    if location.city:
        # City is available - use it as the primary identifier
        location_parts = [location.city]
        if location.region:
            location_parts.append(location.region)
        if location.country:
            location_parts.append(location.country)
        location_content = f"User is located in {', '.join(location_parts)}"
        if location.formatted_address:
            location_content += f" at {location.formatted_address}"
    elif location.formatted_address:
        # No city but have formatted address
        location_content = f"User is located at {location.formatted_address}"
    else:
        # Fallback to coordinates only
        location_content = f"User's current location is at coordinates ({location.latitude}, {location.longitude})"
    
    # Search for existing location memory for this user
    try:
        existing_results = store.es.search(
            index=ES_INDEX_MEMORIES,
            query={
                "bool": {
                    "must": [
                        {"term": {"user_id": location.user_id}},
                        {"term": {"memory_type": MemoryType.LOCATION.value}}
                    ]
                }
            },
            size=1
        )
        
        existing_memory_id = None
        if existing_results["hits"]["hits"]:
            existing_memory_id = existing_results["hits"]["hits"][0]["_id"]
    except Exception:
        existing_memory_id = None
    
    metadata = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "accuracy": location.accuracy,
        "city": location.city,
        "region": location.region,
        "country": location.country,
        "formatted_address": location.formatted_address,
        "updated_at": datetime.utcnow().isoformat()
    }
    
    if existing_memory_id:
        # Update existing location memory
        await store.update_memory(
            existing_memory_id,
            MemoryUpdate(
                content=location_content,
                metadata=metadata
            )
        )
        return {
            "id": existing_memory_id,
            "status": "updated",
            "content": location_content
        }
    else:
        # Create new location memory
        memory_id = await store.store_memory(MemoryCreate(
            user_id=location.user_id,
            content=location_content,
            memory_type=MemoryType.LOCATION,
            metadata=metadata
        ))
        return {
            "id": memory_id,
            "status": "created",
            "content": location_content
        }


@router.get("/location/{user_id}", response_model=dict)
async def get_user_location(
    user_id: str,
    store: ElasticsearchMemoryStore = Depends(get_store)
):
    """
    Get user's stored location.
    
    Returns the most recent location memory for the user.
    """
    try:
        results = store.es.search(
            index=ES_INDEX_MEMORIES,
            query={
                "bool": {
                    "must": [
                        {"term": {"user_id": user_id}},
                        {"term": {"memory_type": MemoryType.LOCATION.value}}
                    ]
                }
            },
            sort=[{"updated_at": "desc"}],
            size=1
        )
        
        if results["hits"]["hits"]:
            hit = results["hits"]["hits"][0]
            return {
                "id": hit["_id"],
                "content": hit["_source"]["content"],
                "metadata": hit["_source"].get("metadata", {}),
                "updated_at": hit["_source"].get("updated_at")
            }
        
        raise HTTPException(status_code=404, detail="No location found for user")
    except NotFoundError:
        raise HTTPException(status_code=404, detail="No location found for user")


# -----------------------------------------------------------------------------
# Health Check
# -----------------------------------------------------------------------------

@router.get("/health")
async def health_check(store: ElasticsearchMemoryStore = Depends(get_store)):
    """
    Check if the memory store is healthy.
    
    Returns status of Elasticsearch connection and indices.
    """
    try:
        # Check Elasticsearch connection
        es_health = store.es.cluster.health()
        return {
            "status": "healthy",
            "elasticsearch": {
                "status": es_health["status"],
                "cluster_name": es_health.get("cluster_name"),
            },
            "indices": {
                "memories": store.es.indices.exists(index=ES_INDEX_MEMORIES),
                "orders": store.es.indices.exists(index=ES_INDEX_ORDERS),
                "users": store.es.indices.exists(index=ES_INDEX_USERS),
            },
            "jina": {
                "model": JINA_MODEL,
                "dimensions": EMBEDDING_DIMS,
            }
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Unhealthy: {str(e)}")

