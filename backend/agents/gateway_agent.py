"""
VoiceCart Gateway Agent
=======================
Main entry point for ASI:One integration. Implements Chat Protocol
for natural language communication and routes requests to the orchestrator.

This agent is discoverable on Agentverse and ASI:One.
"""

import os
import httpx
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

# Configuration
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8001"))
GATEWAY_SEED = os.getenv("GATEWAY_SEED", "voicecart-gateway-seed-treehacks-2026")
BACKEND_URL = os.getenv("VOICECART_BACKEND_URL", "http://localhost:8000")

# Create the gateway agent with mailbox for ASI:One connectivity
gateway_agent = Agent(
    name="VoiceCart",
    seed=GATEWAY_SEED,
    port=GATEWAY_PORT,
    mailbox=True,
    publish_agent_details=True,
)

# Create chat protocol compatible with ASI:One
chat_protocol = Protocol(spec=chat_protocol_spec)


async def process_with_claude_backend(text: str, user_context: Optional[Dict[str, Any]] = None) -> str:
    """
    Forward the user's request to the VoiceCart Claude backend.
    This bridges the Fetch.ai agent to our existing ElevenLabs + Claude stack.
    """
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/api/agent/process",
                json={
                    "message": text,
                    "user_context": user_context or {},
                    "source": "agentverse",
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                return data.get("response", "I couldn't process that request.")
            else:
                return "Sorry, I'm having trouble connecting to my backend. Please try again."
                
    except httpx.TimeoutException:
        return "The request timed out. Please try again with a simpler query."
    except Exception as e:
        return f"An error occurred: {str(e)}"


@chat_protocol.on_message(ChatMessage)
async def handle_chat_message(ctx: Context, sender: str, msg: ChatMessage):
    """
    Handle incoming chat messages from ASI:One or other agents.
    This is the main entry point for voice commerce requests.
    """
    ctx.logger.info(f"Received message from {sender}")
    
    # Send acknowledgement immediately
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(),
            acknowledged_msg_id=msg.msg_id
        ),
    )
    
    # Extract text content from the message
    text_parts = []
    for item in msg.content:
        if isinstance(item, TextContent):
            text_parts.append(item.text)
    
    user_text = " ".join(text_parts)
    ctx.logger.info(f"Processing request: {user_text[:100]}...")
    
    # Process the request through our Claude backend
    response_text = await process_with_claude_backend(user_text)
    
    # Send response back
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(),
            msg_id=uuid4(),
            content=[
                TextContent(type="text", text=response_text),
                # Signal end of session (stateless for now)
                EndSessionContent(type="end-session"),
            ]
        )
    )
    
    ctx.logger.info(f"Sent response to {sender}")


@chat_protocol.on_message(ChatAcknowledgement)
async def handle_acknowledgement(ctx: Context, sender: str, msg: ChatAcknowledgement):
    """Handle acknowledgements (for read receipts, etc.)"""
    ctx.logger.debug(f"Received acknowledgement from {sender} for message {msg.acknowledged_msg_id}")


@gateway_agent.on_event("startup")
async def on_startup(ctx: Context):
    """Log agent startup information."""
    ctx.logger.info(f"VoiceCart Gateway Agent starting...")
    ctx.logger.info(f"Agent address: {ctx.agent.address}")
    ctx.logger.info(f"Backend URL: {BACKEND_URL}")


# Include the chat protocol with manifest publishing for ASI:One discovery
gateway_agent.include(chat_protocol, publish_manifest=True)


if __name__ == "__main__":
    gateway_agent.run()
