#!/bin/bash
# Refresh Shopify Catalog token for the ElevenLabs MCP server
# Usage: ./scripts/refresh-catalog-token.sh
# Prints the fresh token - paste it in ElevenLabs dashboard > MCP server > Authorization header

set -e

# Read from .env.local if not set
if [ -z "$SHOPIFY_CATALOG_CLIENT_ID" ]; then
  if [ -f ".env.local" ]; then
    SHOPIFY_CATALOG_CLIENT_ID=$(grep SHOPIFY_CATALOG_CLIENT_ID .env.local | cut -d'=' -f2)
    SHOPIFY_CATALOG_CLIENT_SECRET=$(grep SHOPIFY_CATALOG_CLIENT_SECRET .env.local | cut -d'=' -f2)
  fi
fi

if [ -z "$SHOPIFY_CATALOG_CLIENT_ID" ]; then
  echo "Error: SHOPIFY_CATALOG_CLIENT_ID not set"
  exit 1
fi

TOKEN=$(curl -s -X POST "https://api.shopify.com/auth/access_token" \
  -H "Content-Type: application/json" \
  -d "{\"client_id\":\"$SHOPIFY_CATALOG_CLIENT_ID\",\"client_secret\":\"$SHOPIFY_CATALOG_CLIENT_SECRET\",\"grant_type\":\"client_credentials\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

echo "Fresh token (valid 60 min):"
echo ""
echo "Bearer $TOKEN"
echo ""
echo "Paste this as the Authorization header value in ElevenLabs dashboard."
