#!/bin/bash
# Deploy VoiceCart agent to ElevenLabs
# Usage: ELEVENLABS_API_KEY=sk_xxx ./scripts/deploy-agent.sh
#
# This script creates a new ElevenLabs agent with the full VoiceCart config.
# After running, copy the agent_id from the output into your .env.local

set -e

if [ -z "$ELEVENLABS_API_KEY" ]; then
  # Try to read from .env.local
  if [ -f ".env.local" ]; then
    ELEVENLABS_API_KEY=$(grep ELEVENLABS_API_KEY .env.local | cut -d'=' -f2)
  fi
  if [ -z "$ELEVENLABS_API_KEY" ]; then
    echo "Error: ELEVENLABS_API_KEY not set. Pass it as env var or add to .env.local"
    exit 1
  fi
fi

# Read the agent config
CONFIG_FILE="elevenlabs-agent/agent_configs/voicecart_agent.json"
if [ ! -f "$CONFIG_FILE" ]; then
  echo "Error: $CONFIG_FILE not found. Run from frontend/ directory."
  exit 1
fi

echo "Creating VoiceCart agent on ElevenLabs..."

# Create the agent via API
RESPONSE=$(curl -s -X POST "https://api.elevenlabs.io/v1/convai/agents/create" \
  -H "xi-api-key: $ELEVENLABS_API_KEY" \
  -H "Content-Type: application/json" \
  -d @"$CONFIG_FILE")

# Extract agent ID
AGENT_ID=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('agent_id',''))" 2>/dev/null)

if [ -z "$AGENT_ID" ]; then
  echo "Error creating agent:"
  echo "$RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$RESPONSE"
  exit 1
fi

echo ""
echo "Agent created successfully!"
echo "Agent ID: $AGENT_ID"
echo ""
echo "Next steps:"
echo "1. Update .env.local with: AGENT_ID=$AGENT_ID"
echo "2. Add MCP servers to the agent (see below)"
echo ""

# Now add the Allbirds MCP server
echo "Adding Allbirds MCP server..."
MCP1_RESPONSE=$(curl -s -X POST "https://api.elevenlabs.io/v1/convai/agents/$AGENT_ID/add-mcp-server" \
  -H "xi-api-key: $ELEVENLABS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Shopify Storefront MCP",
    "description": "MCP server for browsing and shopping on Shopify stores (Allbirds)",
    "server_type": "sse",
    "server_url": "https://mcpstorefront.com/?store=allbirds.com&mode=prompt",
    "tool_approval_mode": "no_approval"
  }')
echo "Allbirds MCP: $MCP1_RESPONSE"

# Add the Shopify Catalog MCP server (if we have credentials)
if [ -n "$SHOPIFY_CATALOG_CLIENT_ID" ] && [ -n "$SHOPIFY_CATALOG_CLIENT_SECRET" ]; then
  echo ""
  echo "Getting Shopify Catalog token..."
  TOKEN=$(curl -s -X POST "https://api.shopify.com/auth/access_token" \
    -H "Content-Type: application/json" \
    -d "{\"client_id\":\"$SHOPIFY_CATALOG_CLIENT_ID\",\"client_secret\":\"$SHOPIFY_CATALOG_CLIENT_SECRET\",\"grant_type\":\"client_credentials\"}" \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

  echo "Adding Shopify Catalog MCP server..."
  MCP2_RESPONSE=$(curl -s -X POST "https://api.elevenlabs.io/v1/convai/agents/$AGENT_ID/add-mcp-server" \
    -H "xi-api-key: $ELEVENLABS_API_KEY" \
    -H "Content-Type: application/json" \
    -d "{
      \"name\": \"Shopify Catalog (Global)\",
      \"description\": \"Search products across all Shopify stores globally\",
      \"server_type\": \"streamable_http\",
      \"server_url\": \"https://discover.shopifyapps.com/global/mcp\",
      \"headers\": {\"Authorization\": \"Bearer $TOKEN\"},
      \"tool_approval_mode\": \"no_approval\"
    }")
  echo "Catalog MCP: $MCP2_RESPONSE"
  echo ""
  echo "Note: Shopify Catalog token expires in 60 min. Run ./scripts/refresh-catalog-token.sh to refresh."
fi

echo ""
echo "Done! Update your .env.local:"
echo "  AGENT_ID=$AGENT_ID"
