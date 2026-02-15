"""
VoiceCart Multi-Agent Runner
============================
Runs all VoiceCart agents using Fetch.ai Bureau for coordination.

Usage:
    python run_agents.py              # Run all agents
    python run_agents.py gateway      # Run only gateway agent
    python run_agents.py --help       # Show help

Environment Variables:
    GATEWAY_PORT (default: 8001)
    ORCHESTRATOR_PORT (default: 8002)
    SEARCH_PORT (default: 8003)
    COMPARE_PORT (default: 8004)
    PAYMENT_PORT (default: 8005)
    
    GATEWAY_SEED, ORCHESTRATOR_SEED, etc. - Agent seeds for identity
    VOICECART_BACKEND_URL - URL of the FastAPI backend
    BRIGHT_DATA_API_TOKEN - For web scraping
    ELASTICSEARCH_URL - For semantic search
"""

import sys
import os

# Note: uagents imports are done here since this script is specifically for running agents
# The main FastAPI app (app.py) doesn't need uagents
from uagents import Bureau

# Direct imports (not through __init__.py to avoid circular issues)
from agents.gateway_agent import gateway_agent
from agents.orchestrator_agent import orchestrator_agent
from agents.search_agent import search_agent
from agents.compare_agent import compare_agent
from agents.payment_agent import payment_agent


def print_banner():
    """Print startup banner."""
    print("""
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║   ██╗   ██╗ ██████╗ ██╗ ██████╗███████╗ ██████╗ █████╗ ██████╗████████╗║
║   ██║   ██║██╔═══██╗██║██╔════╝██╔════╝██╔════╝██╔══██╗██╔══██╗╚══██╔══╝║
║   ██║   ██║██║   ██║██║██║     █████╗  ██║     ███████║██████╔╝   ██║   ║
║   ╚██╗ ██╔╝██║   ██║██║██║     ██╔══╝  ██║     ██╔══██║██╔══██╗   ██║   ║
║    ╚████╔╝ ╚██████╔╝██║╚██████╗███████╗╚██████╗██║  ██║██║  ██║   ██║   ║
║     ╚═══╝   ╚═════╝ ╚═╝ ╚═════╝╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝   ║
║                                                               ║
║              Agentverse Multi-Agent System                    ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
    """)


def print_agent_info():
    """Print information about all agents."""
    print("\n📦 Agent Configuration:")
    print("─" * 50)
    
    agents_info = [
        ("Gateway", gateway_agent, "Main entry point for ASI:One"),
        ("Orchestrator", orchestrator_agent, "Coordinates multi-agent workflow"),
        ("Search", search_agent, "Searches products across platforms"),
        ("Compare", compare_agent, "Compares prices and finds deals"),
        ("Payment", payment_agent, "Handles $1 USDC service fees"),
    ]
    
    for name, agent, description in agents_info:
        print(f"\n  🤖 {name} Agent")
        print(f"     Address: {agent.address}")
        print(f"     Port: {agent._port}")
        print(f"     Description: {description}")
    
    print("\n" + "─" * 50)


def run_all_agents():
    """Run all agents using Bureau."""
    print_banner()
    
    # Create Bureau to manage all agents
    bureau = Bureau(
        endpoint=["http://127.0.0.1:8000/submit"],
        port=8000,
    )
    
    # Add all agents to the bureau
    bureau.add(gateway_agent)
    bureau.add(orchestrator_agent)
    bureau.add(search_agent)
    bureau.add(compare_agent)
    bureau.add(payment_agent)
    
    print_agent_info()
    
    print("\n🚀 Starting all agents...")
    print("   Press Ctrl+C to stop\n")
    
    # Run the bureau
    bureau.run()


def run_single_agent(agent_name: str):
    """Run a single agent by name."""
    agents = {
        "gateway": gateway_agent,
        "orchestrator": orchestrator_agent,
        "search": search_agent,
        "compare": compare_agent,
        "payment": payment_agent,
    }
    
    agent_name = agent_name.lower()
    
    if agent_name not in agents:
        print(f"❌ Unknown agent: {agent_name}")
        print(f"   Available agents: {', '.join(agents.keys())}")
        sys.exit(1)
    
    agent = agents[agent_name]
    
    print_banner()
    print(f"\n🚀 Starting {agent_name.title()} Agent...")
    print(f"   Address: {agent.address}")
    print(f"   Port: {agent._port}")
    print("   Press Ctrl+C to stop\n")
    
    agent.run()


def print_help():
    """Print help message."""
    print("""
VoiceCart Agentverse Runner
===========================

Usage:
    python run_agents.py              Run all agents with Bureau
    python run_agents.py <agent>      Run a single agent
    python run_agents.py --help       Show this help message

Available Agents:
    gateway       Main entry point for ASI:One (Chat Protocol)
    orchestrator  Coordinates multi-agent workflow
    search        Searches products across platforms
    compare       Compares prices and finds best deals
    payment       Handles Fetch.ai Payment Protocol

Environment Variables:
    GATEWAY_SEED          Seed for gateway agent identity
    VOICECART_BACKEND_URL URL of FastAPI backend (default: http://localhost:8000)
    BRIGHT_DATA_API_TOKEN API token for Bright Data web scraping
    ELASTICSEARCH_URL     URL for Elasticsearch semantic search

Examples:
    python run_agents.py                    # Run all agents
    python run_agents.py gateway            # Run only gateway
    GATEWAY_PORT=9001 python run_agents.py  # Custom port
    """)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        
        if arg in ["--help", "-h", "help"]:
            print_help()
        else:
            run_single_agent(arg)
    else:
        run_all_agents()
