"""
VoiceCart Agentverse Integration
================================
Multi-agent system for ASI:One discovery and monetization.

Architecture:
- Gateway Agent: Main entry point, handles Chat Protocol for ASI:One
- Search Agent: Searches products across platforms
- Compare Agent: Compares prices and finds best deals
- Payment Agent: Handles Fetch.ai Payment Protocol ($1 USDC service fee)
- Orchestrator Agent: Coordinates the multi-agent workflow

Note: Agent imports are lazy to avoid loading uagents when only using api_router.
Import agents explicitly when needed: from agents.gateway_agent import gateway_agent
"""

# Lazy imports - only load when explicitly requested
# This avoids uagents compatibility issues when running the main FastAPI app

def get_gateway_agent():
    from .gateway_agent import gateway_agent
    return gateway_agent

def get_orchestrator_agent():
    from .orchestrator_agent import orchestrator_agent
    return orchestrator_agent

def get_search_agent():
    from .search_agent import search_agent
    return search_agent

def get_compare_agent():
    from .compare_agent import compare_agent
    return compare_agent

def get_payment_agent():
    from .payment_agent import payment_agent
    return payment_agent

__all__ = [
    "get_gateway_agent",
    "get_orchestrator_agent", 
    "get_search_agent",
    "get_compare_agent",
    "get_payment_agent",
]
