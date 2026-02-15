"""
VoiceCart Backend API
=====================
Main FastAPI application for VoiceCart - Voice-First Agentic Commerce.
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import routers
from memory import router as memory_router, initialize_memory_store, cleanup_memory_store
from agents.api_router import router as agent_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print("🚀 VoiceCart API starting up...")
    await initialize_memory_store()
    yield
    # Shutdown
    print("👋 VoiceCart API shutting down...")
    await cleanup_memory_store()


app = FastAPI(
    title="VoiceCart API",
    description="Voice-First Agentic Commerce Backend",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(memory_router)
app.include_router(agent_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "VoiceCart API",
        "version": "0.1.0",
        "description": "Voice-First Agentic Commerce Backend",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=True,
    )
