# VoiceCart — Agentic Checkout Implementation Plan

## Goal

End-to-end agentic commerce: **User speaks → Agent finds product → Agent creates checkout → Embedded payment UI → Order confirmed** — all without leaving VoiceCart.

---

## Current State

| Component | Status | Details |
|-----------|--------|---------|
| Voice agent | Working | ElevenLabs WebRTC + Claude Haiku 4.5 LLM |
| Product search (Allbirds) | Working | Allbirds Storefront MCP with UI resources |
| Product search (Global) | Working | Shopify Catalog MCP with text fallback cards |
| Cart (Allbirds) | Working | `update_cart` creates cart, shows cart UI |
| Checkout | **Broken** | Cart iframe link doesn't open; no embedded checkout |
| Payment | **Not implemented** | No agentic payment flow |

### Credential Constraint

Our Shopify OAuth credentials (`619400cd...`) have scope `read_global_api_catalog_search` only. The Checkout MCP at `https://allbirds.com/api/ucp/mcp` returns **"Access disabled"** with these credentials. We need a different approach.

---

## Architecture: Two-Path Strategy

### Path A: Cart Permalink + Checkout Kit (Works NOW — no new credentials needed)

```
Agent finds product via Allbirds MCP
    → gets variant ID from product details
    → generates cart permalink: https://allbirds.com/cart/{variantId}:{qty}
    → opens in <shopify-checkout> web component (popup)
    → buyer completes payment on Shopify's trusted UI
    → checkout:complete event fires
    → agent confirms order via voice
```

**Why this works:** Cart permalinks are public URLs that create Shopify checkouts directly. The `<shopify-checkout>` web component from `@shopify/checkout-kit` can embed any Shopify checkout URL as a popup/sheet — no OAuth needed.

### Path B: Full Checkout MCP (Requires checkout-scoped credentials)

```
Agent finds product via Allbirds MCP
    → Next.js API route calls create_checkout via MCP
    → API route calls update_checkout with buyer info
    → Status: requires_escalation → get continue_url
    → opens continue_url in <shopify-checkout> web component
    → checkout:complete event fires
    → API route calls complete_checkout
    → agent confirms order via voice
```

**Why this is better:** Agent controls the entire checkout — can pre-fill buyer info, apply discounts, manage the state machine. This is true "agentic commerce."

**Blocker:** Need OAuth credentials with checkout scope. Options:
1. Register a new Shopify app with checkout permissions
2. Contact Shopify DevRel at TreeHacks for hackathon credentials
3. Use the Allbirds Storefront MCP's built-in checkout flow if it exposes one

### Implementation Priority

**Build Path A first** (guaranteed to work for demo), then upgrade to Path B if credentials are obtained.

---

## Implementation Steps

### Step 1: Install & Register Shopify Checkout Kit

**File:** `frontend/components/CheckoutSheet.tsx` (NEW)

Create a React wrapper around the `<shopify-checkout>` web component:

```tsx
'use client';

import { useEffect, useRef, useCallback } from 'react';

let registered = false;
async function registerCheckoutKit() {
  if (registered || typeof window === 'undefined') return;
  try {
    // Load from CDN (no npm install needed)
    const script = document.createElement('script');
    script.type = 'module';
    script.src = 'https://cdn.shopify.com/shopifycloud/checkout-web/component/unstable/kit.js';
    document.head.appendChild(script);
    registered = true;
  } catch (e) {
    console.error('Failed to load Checkout Kit:', e);
  }
}

interface CheckoutSheetProps {
  onComplete?: (orderConfirmation: any) => void;
  onClose?: () => void;
}

export function useCheckoutSheet({ onComplete, onClose }: CheckoutSheetProps) {
  const checkoutRef = useRef<any>(null);

  useEffect(() => {
    registerCheckoutKit();
  }, []);

  useEffect(() => {
    const el = checkoutRef.current;
    if (!el) return;

    const handleComplete = (event: any) => onComplete?.(event.target.orderConfirmation);
    const handleClose = () => onClose?.();

    el.addEventListener('checkout:complete', handleComplete);
    el.addEventListener('checkout:close', handleClose);

    return () => {
      el.removeEventListener('checkout:complete', handleComplete);
      el.removeEventListener('checkout:close', handleClose);
    };
  }, [onComplete, onClose]);

  const openCheckout = useCallback((checkoutUrl: string) => {
    const el = checkoutRef.current;
    if (!el) return;
    el.src = checkoutUrl;
    el.open();
  }, []);

  return { checkoutRef, openCheckout };
}
```

### Step 2: Generate Cart Permalink from Agent Results

**File:** `frontend/components/ConversationalCommerce.tsx` (EDIT)

When the agent calls `get_product_details` or returns product data from Allbirds, extract the variant ID and build a cart permalink:

```typescript
// In the onMCPToolCall handler, after processing product results:
// Extract variant ID from Allbirds product data
function buildCartPermalink(variantId: string, quantity: number = 1): string {
  return `https://allbirds.com/cart/${variantId}:${quantity}`;
}
```

Update the `redirect_to_checkout` client tool to use the Checkout Kit instead of `window.open`:

```typescript
redirect_to_checkout: async ({ url }: { url: string }) => {
  // If it's a Shopify URL, open in Checkout Kit
  if (url.includes('allbirds.com') || url.includes('shopify.com')) {
    openCheckout(url);
    return "Opening embedded checkout...";
  }
  // Fallback for non-Shopify URLs
  window.open(url, "_blank", "noopener,noreferrer");
  return "Redirected to checkout";
},
```

### Step 3: Add "Buy Now" Flow to Product Cards

**File:** `frontend/components/ConversationalCommerce.tsx` (EDIT)

For Allbirds products (UI resource cards), add a "Buy Now" button that:
1. Extracts variant ID from the MCP-UI resource data
2. Builds cart permalink
3. Opens in Checkout Kit popup

For the existing cart UI resource (from `update_cart`), intercept the checkout button click and open in Checkout Kit instead.

### Step 4: Update Agent Prompt for Checkout Flow

**ElevenLabs Agent Config** (via API)

Add checkout instructions to the agent prompt:

```
## Checkout Flow (Allbirds)
When the user wants to buy an Allbirds product:
1. Use get_product_details to get full variant info
2. Call the client tool redirect_to_checkout with the cart permalink:
   https://allbirds.com/cart/{variantId}:{quantity}
3. Tell the user: "I'm opening checkout for [product]. Complete your payment in the popup."
4. After checkout:complete, confirm: "Order placed! You'll get a confirmation email."

NEVER redirect to external checkout pages. Always use the embedded checkout.
```

### Step 5: Handle Checkout Completion

**File:** `frontend/components/ConversationalCommerce.tsx` (EDIT)

When `checkout:complete` fires:
1. Show a success overlay (similar to `orderConfirmation` state)
2. Send a message to the agent: "Checkout complete for [product]"
3. Agent confirms via voice
4. Clear the product cards after 5 seconds

### Step 6: (Path B) Backend API Routes for Checkout MCP

Only implement if we obtain checkout-scoped credentials.

**Files to create:**
- `frontend/app/api/checkout/create/route.ts`
- `frontend/app/api/checkout/update/route.ts`
- `frontend/app/api/checkout/complete/route.ts`
- `frontend/app/api/checkout/status/route.ts`

Each route proxies JSON-RPC calls to `https://allbirds.com/api/ucp/mcp`:

```typescript
// POST /api/checkout/create
// Body: { variantId, quantity, buyerEmail }
// 1. Get JWT from Shopify OAuth
// 2. Call create_checkout via MCP
// 3. If status === 'requires_escalation', return continue_url
// 4. If status === 'ready_for_complete', call complete_checkout
```

Hardcoded demo buyer for the hackathon:
```typescript
const DEMO_BUYER = {
  email: "demo@voicecart.app",
  first_name: "VoiceCart",
  last_name: "Demo",
  address: {
    line1: "450 Serra Mall",
    city: "Stanford",
    state: "CA",
    postal_code: "94305",
    country: "US"
  }
};
```

### Step 7: (Path B) Checkout State Machine

Handle the Checkout MCP status flow in the API routes:

```
incomplete → update with buyer info → check status
requires_escalation → return continue_url to frontend → Checkout Kit
ready_for_complete → complete_checkout with payment credentials
complete_in_progress → poll get_checkout
completed → return order confirmation
```

---

## File Changes Summary

| File | Change | Priority |
|------|--------|----------|
| `components/CheckoutSheet.tsx` | **NEW** — React wrapper for `<shopify-checkout>` | P0 |
| `components/ConversationalCommerce.tsx` | EDIT — Integrate CheckoutSheet, update client tools, add Buy Now to cards | P0 |
| ElevenLabs agent prompt | EDIT — Add checkout flow instructions | P0 |
| `app/api/checkout/create/route.ts` | **NEW** — Checkout MCP proxy (Path B only) | P1 |
| `app/api/checkout/update/route.ts` | **NEW** — Update checkout (Path B only) | P1 |
| `app/api/checkout/complete/route.ts` | **NEW** — Complete checkout (Path B only) | P1 |
| `app/api/checkout/status/route.ts` | **NEW** — Poll checkout status (Path B only) | P1 |
| `.env.local` | EDIT — Add checkout credentials if obtained | P1 |

---

## Demo Flow

1. User: "I want to buy some running shoes"
2. Agent searches Allbirds → shows product cards
3. User taps "Buy Now" on Tree Dasher 2 ($120)
4. Checkout Kit popup opens with pre-filled cart
5. User enters payment (or uses Shop Pay) on Shopify's trusted UI
6. `checkout:complete` fires → success overlay
7. Agent: "Your Tree Dasher 2 has been ordered! Confirmation email on its way."

**For judges:** The entire flow — voice search → product display → embedded checkout → order confirmation — happens within VoiceCart. No app switching, no external redirects.

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Checkout Kit CDN blocked by ad blockers | Can't show embedded checkout | Detect and fall back to `window.open` |
| Cart permalink doesn't generate checkout | No embedded payment UI | Fall back to direct product URL redirect |
| Checkout Kit events don't fire (cross-origin) | Can't detect completion | Show manual "I completed my order" button |
| Shopify checkout-scoped credentials unavailable | Can't implement Path B | Path A (cart permalink) works without them |

---

## Environment Variables (New)

```bash
# Only needed for Path B (Checkout MCP)
SHOPIFY_CHECKOUT_CLIENT_ID=       # OAuth client with checkout scope
SHOPIFY_CHECKOUT_CLIENT_SECRET=   # OAuth secret with checkout scope
```

---

## Testing Checklist

- [ ] `<shopify-checkout>` web component loads from CDN
- [ ] Cart permalink `https://allbirds.com/cart/{variantId}:1` creates valid checkout
- [ ] Checkout Kit popup opens with correct product
- [ ] `checkout:complete` event fires after payment
- [ ] Success overlay shows with order details
- [ ] Agent confirms order via voice
- [ ] Fallback to `window.open` works when Checkout Kit fails
- [ ] Ad blocker detection works
- [ ] `npm run build` succeeds
