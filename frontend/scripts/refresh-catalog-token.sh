#!/bin/bash
# Refresh Shopify Catalog token for the ElevenLabs MCP server
# Usage: ./scripts/refresh-catalog-token.sh
# Automatically updates the MCP server on ElevenLabs via API

set -e

# Read from .env.local if not set
if [ -f ".env.local" ]; then
  [ -z "$SHOPIFY_CATALOG_CLIENT_ID" ] && SHOPIFY_CATALOG_CLIENT_ID=$(grep SHOPIFY_CATALOG_CLIENT_ID .env.local | cut -d'=' -f2)
  [ -z "$SHOPIFY_CATALOG_CLIENT_SECRET" ] && SHOPIFY_CATALOG_CLIENT_SECRET=$(grep SHOPIFY_CATALOG_CLIENT_SECRET .env.local | cut -d'=' -f2)
  [ -z "$ELEVENLABS_API_KEY" ] && ELEVENLABS_API_KEY=$(grep ELEVENLABS_API_KEY .env.local | cut -d'=' -f2)
fi

if [ -z "$SHOPIFY_CATALOG_CLIENT_ID" ]; then
  echo "Error: SHOPIFY_CATALOG_CLIENT_ID not set"
  exit 1
fi

# MCP server ID for Shopify Catalog (Global)
MCP_SERVER_ID="${CATALOG_MCP_SERVER_ID:-nDtssymJr1V1OJ86Z5Q9}"

echo "Getting fresh Shopify Catalog token..."
TOKEN=$(curl -s -X POST "https://api.shopify.com/auth/access_token" \
  -H "Content-Type: application/json" \
  -d "{\"client_id\":\"$SHOPIFY_CATALOG_CLIENT_ID\",\"client_secret\":\"$SHOPIFY_CATALOG_CLIENT_SECRET\",\"grant_type\":\"client_credentials\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

if [ -z "$TOKEN" ]; then
  echo "Error: Failed to get token"
  exit 1
fi

echo "Token obtained (valid 60 min)"

# Auto-update MCP server if we have ElevenLabs API key
if [ -n "$ELEVENLABS_API_KEY" ]; then
  echo "Updating MCP server $MCP_SERVER_ID on ElevenLabs..."
  RESULT=$(curl -s -X PATCH "https://api.elevenlabs.io/v1/convai/mcp-servers/$MCP_SERVER_ID" \
    -H "xi-api-key: $ELEVENLABS_API_KEY" \
    -H "Content-Type: application/json" \
    -d "{\"request_headers\": {\"Authorization\": \"Bearer $TOKEN\"}}")

  if echo "$RESULT" | python3 -c "import sys,json; d=json.load(sys.stdin); print('id' in d)" 2>/dev/null | grep -q True; then
    echo "MCP server updated successfully!"
  else
    echo "Warning: MCP server update may have failed:"
    echo "$RESULT" | python3 -m json.tool 2>/dev/null || echo "$RESULT"
  fi
else
  echo ""
  echo "Bearer $TOKEN"
  echo ""
  echo "No ELEVENLABS_API_KEY found — paste token manually in ElevenLabs dashboard."
fi
