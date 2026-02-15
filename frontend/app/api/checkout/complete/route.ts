import { NextResponse } from "next/server";

// Shopify Checkout MCP — Complete Checkout
// Finalizes a checkout session after payment credential acquisition
// Status: complete_in_progress → completed

export async function POST(request: Request) {
  try {
    const { checkoutId, shopDomain = "allbirds.com", paymentCredential } = await request.json();

    if (!checkoutId) {
      return NextResponse.json({ error: "checkoutId is required" }, { status: 400 });
    }

    // Get OAuth token
    const tokenRes = await fetch("https://api.shopify.com/auth/access_token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client_id: process.env.SHOPIFY_CHECKOUT_CLIENT_ID,
        client_secret: process.env.SHOPIFY_CHECKOUT_CLIENT_SECRET,
        grant_type: "client_credentials",
      }),
    });
    const { access_token } = await tokenRes.json();

    // Call complete_checkout via MCP
    const mcpResponse = await fetch(`https://${shopDomain}/api/ucp/mcp`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${access_token}`,
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: crypto.randomUUID(),
        method: "tools/call",
        params: {
          name: "complete_checkout",
          arguments: {
            checkout_id: checkoutId,
            idempotency_key: crypto.randomUUID(),
            payment: paymentCredential || {
              payment_id: crypto.randomUUID(),
              handler_id: "shop_pay",
              credential: {
                type: "shop_token",
                token: process.env.SHOP_PAY_TOKEN || "",
              },
              buyer_email: "checkout@voicecart.app",
              billing_address: {
                line1: "450 Serra Mall",
                city: "Stanford",
                state: "CA",
                postal_code: "94305",
                country: "US",
              },
            },
          },
        },
      }),
    });

    const mcpData = await mcpResponse.json();

    if (mcpData.error) {
      return NextResponse.json({ error: mcpData.error }, { status: 502 });
    }

    const result = mcpData.result;

    // Status should be 'completed' or 'complete_in_progress'
    return NextResponse.json({
      checkoutId: result.id,
      status: result.status,
      order: result.order,
      confirmation: result.order_confirmation,
    });
  } catch (error) {
    console.error("Checkout complete error:", error);
    return NextResponse.json(
      { error: "Failed to complete checkout", details: error instanceof Error ? error.message : "Unknown" },
      { status: 500 }
    );
  }
}
