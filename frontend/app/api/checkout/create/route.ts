import { NextResponse } from "next/server";

// Shopify Checkout MCP — Create Checkout
// Proxies JSON-RPC 2.0 calls to https://{shop-domain}/api/ucp/mcp
// Status flow: incomplete → requires_escalation → ready_for_complete → completed

const DEFAULT_BUYER = {
  email: "checkout@voicecart.app",
  first_name: "VoiceCart",
  last_name: "User",
  address: {
    line1: "450 Serra Mall",
    city: "Stanford",
    state: "CA",
    postal_code: "94305",
    country: "US",
  },
};

async function getShopifyCheckoutToken(): Promise<string> {
  const res = await fetch("https://api.shopify.com/auth/access_token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      client_id: process.env.SHOPIFY_CHECKOUT_CLIENT_ID,
      client_secret: process.env.SHOPIFY_CHECKOUT_CLIENT_SECRET,
      grant_type: "client_credentials",
    }),
  });
  const data = await res.json();
  return data.access_token;
}

export async function POST(request: Request) {
  try {
    const { variantId, quantity = 1, shopDomain = "allbirds.com" } = await request.json();

    if (!variantId) {
      return NextResponse.json({ error: "variantId is required" }, { status: 400 });
    }

    // Get OAuth token with checkout scope
    const token = await getShopifyCheckoutToken();

    // Call create_checkout via Shopify Checkout MCP (JSON-RPC 2.0)
    const mcpResponse = await fetch(`https://${shopDomain}/api/ucp/mcp`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: crypto.randomUUID(),
        method: "tools/call",
        params: {
          name: "create_checkout",
          arguments: {
            idempotency_key: crypto.randomUUID(),
            checkout: {
              currency: "USD",
              line_items: [{ quantity, item: { id: variantId } }],
              buyer: DEFAULT_BUYER,
            },
          },
        },
      }),
    });

    const mcpData = await mcpResponse.json();

    if (mcpData.error) {
      return NextResponse.json({ error: mcpData.error }, { status: 502 });
    }

    const checkout = mcpData.result;

    // Handle status-based routing
    // incomplete → needs more buyer data
    // requires_escalation → open continue_url in Checkout Kit
    // ready_for_complete → can call complete_checkout
    return NextResponse.json({
      checkoutId: checkout.id,
      status: checkout.status,
      continue_url: checkout.continue_url,
      totals: checkout.totals,
      messages: checkout.messages,
    });
  } catch (error) {
    console.error("Checkout create error:", error);
    return NextResponse.json(
      { error: "Failed to create checkout", details: error instanceof Error ? error.message : "Unknown" },
      { status: 500 }
    );
  }
}
