# VoiceCart — Voice-First Agentic Commerce

## The One-Liner

Talk to buy anything. Your AI shopping agent understands you, finds it, and pays for it.

## The Problem

Ordering anything online still requires: open app → search → scroll → pick size/variant → add to cart → enter payment → confirm. That's 6+ steps for a Red Bull. Every delivery app is its own silo — DoorDash for food, Instacart for groceries, Amazon for everything else. No single interface, no memory of what you like.

**VoiceCart is a universal voice-first shopping agent that orders from any platform through pluggable MCPs — and pays autonomously via Visa.**

## Core Philosophy

- **Voice-first, zero-friction** — talk to buy. No typing, no browsing, no app-switching.
- **Pluggable commerce** — DoorDash, Instacart, Shopify, Uber Eats, Grab — all behind one voice interface via MCPs.
- **Agent handles payment** — Visa agent payment protocol. No entering credit cards. The agent has tokenized credentials with spending guardrails.
- **Context-aware** — remembers your preferences (via Elasticsearch + Jina embeddings), knows your location, and (stretch) reads your wearable data to make smarter recommendations.

---

## How It Works

### Two Modes

**Mode 1: Direct Orders (user knows what they want)**

> User: "Order me a 12-pack of Red Bull"
> Agent: "Found Red Bull 12-pack on DoorDash for $21.99 and Instacart for $19.49. Ordering from Instacart. Visa charged $19.49. Arriving in 25 min."

The agent:

1. Hears the request via voice
2. Queries multiple delivery MCPs in parallel
3. Compares prices across platforms
4. Orders from the cheapest/fastest option
5. Pays via Visa agent payment protocol
6. Confirms with voice + generative UI (product card)

**Mode 2: Smart Recommendations (user is vague)**

> User: "I'm in Palo Alto, recommend me something to eat"
> Agent: "Based on your location near University Ave, and that you usually go for Asian food under $15 — here are 3 options: [shows cards] Ramen from Marufuku ($13.50 on DoorDash), Poke bowl from Oren's ($12.00 on Uber Eats), or Banh Mi from Sunrise ($9.50 pickup). Which one sounds good?"

The agent uses:

1. **Location** — what's nearby and available
2. **Memory layer (Elasticsearch)** — semantic search over past orders, cuisine preferences, budget patterns using Jina embeddings
3. **Wearable data (stretch)** — sleep/stress/activity → nutritional recommendations
4. **Time context** — breakfast vs lunch vs late-night suggestions

---

## UX: Voice + Generative UI

### Interface

- **Voice agent orb** — always listening, volume-reactive animation
- **Generative UI product cards** — rendered dynamically via MCP-UI when products are found
- **Three states:**
  - **Initial** — landing page with "Start shopping" button
  - **Listening** — animated orb + voice interaction
  - **Results** — compact header + horizontally scrollable product cards with price comparison
- **One-tap actions** — cards have "Order Now" / "Add to Cart" / "Compare" buttons
- **Voice confirmation** — agent confirms orders audibly + shows card

### Why Voice Wins for Commerce

- Faster than typing on mobile (especially for repeat orders)
- Hands-free — cooking, driving, working out
- Natural for vague requests ("something healthy for dinner")
- The demo is immediately impressive (talk → products appear → ordered)

---

## Technical Architecture

### Foundation

Built with:

- Next.js 14 (App Router) + TypeScript
- ElevenLabs Conversational AI (WebRTC voice)
- MCP-UI client for generative product cards
- Tailwind + Framer Motion + shadcn/ui
- Deployed on Vercel

### Full Architecture

```
User Voice Input
    |
    v
ElevenLabs Voice Agent (WebRTC)
    |
    v
Claude Agent SDK (reasoning brain)
    |
    ├── Tool: DoorDash MCP ─────────── food delivery (search + order)
    ├── Tool: Shopify MCP ──────────── general shopping (search + checkout)
    ├── Tool: [Pluggable MCPs] ─────── Uber Eats, Grab, Instacart, etc.
    |
    ├── Tool: Bright Data MCP ──────── web search (restaurants, reviews, clinical evidence)
    |
    ├── Tool: Visa MCP ─────────────── merchant payments (tokenized + guardrails)
    |
    ├── Tool: Elasticsearch ────────── context memory (Jina embeddings)
    |   ├── User preferences index
    |   ├── Order history index
    |   └── Restaurant/menu index (fed by Bright Data)
    |
    ├── Tool: Location API ─────────── what's nearby
    └── Tool: Health Data (stretch) ── wearable context
    |
    v
MCP-UI Renderer → Generative Product Cards
    |
    v
Voice Response + Visual Confirmation
    |
    v
Fetch.ai Gateway Agent ────────────── discoverable on ASI:One + monetization
```

### Key Technical Components

| Component      | Tool                                  | Role                                                                         |
| -------------- | ------------------------------------- | ---------------------------------------------------------------------------- |
| Voice agent    | ElevenLabs Conversational AI          | Real-time voice via WebRTC, ASR + TTS                                        |
| Agent brain    | Claude Agent SDK (Anthropic)          | Reasoning, tool selection, multi-MCP orchestration                           |
| Food delivery  | DoorDash MCP                          | Search restaurants, order food                                               |
| Shopping       | Shopify Storefront MCP                | General product search + checkout                                            |
| Web search     | Bright Data MCP (@brightdata/mcp)     | Web search for restaurants, reviews, clinical evidence — feeds Elasticsearch |
| Payments       | Visa MCP / Agent Payment Protocol     | Tokenized payments, budget guardrails                                        |
| Context memory | Elasticsearch Cloud + Jina embeddings | Semantic search over user prefs, order history, menus                        |
| Agent network  | Fetch.ai uAgents + Agentverse         | ASI:One discovery + payment protocol monetization                            |
| UI rendering   | MCP-UI Client (@mcp-ui/client)        | Dynamic product cards from MCP responses                                     |
| Location       | Browser Geolocation API               | Context for nearby restaurants/stores                                        |
| Health data    | Apple HealthKit API (stretch)         | Sleep, stress, activity for smart recs                                       |
| Frontend       | Next.js 14 + Vercel                   | Web app deployment                                                           |
| Distribution   | Poke (npx poke)                       | Wrap as MCP recipe, distribute via text                                      |

---

## Pluggable MCP Architecture

The killer technical feature — any commerce platform becomes a "plugin":

```
┌─────────────────────────────────────────┐
│           VoiceCart Agent Brain          │
│         (Claude Agent SDK)              │
│                                         │
│   "Order me ramen"                      │
│         │                               │
│         ├── Bright Data: search nearby   │
│         │   restaurants, reviews, menus  │
│         │   → indexed into Elasticsearch │
│         │                               │
│         ├── Elasticsearch: semantic      │
│         │   search over indexed data +   │
│         │   user prefs + order history   │
│         │   → best match: Marufuku Ramen │
│         │                               │
│         ├── DoorDash MCP: place order    │
│         │   → Tonkotsu Ramen, $13.50    │
│         │                               │
│         ├── Visa MCP → Pay $13.50       │
│         └── Return confirmation         │
└─────────────────────────────────────────┘
```

**Bright Data = web search** (find restaurants, scrape reviews, search clinical evidence).
**MCPs = ordering** (DoorDash, Shopify, etc. actually place the order + pay via Visa).
Adding a new ordering platform = adding a new MCP server URL.

---

## Context Memory Layer (Elasticsearch + Jina)

Instead of a simple KV store, we use Elasticsearch with Jina embeddings for semantic context memory. This powers smart recommendations and enables queries like "something like what I had last week but cheaper."

### Three Elasticsearch Indices

**1. User Context Index** — preferences with semantic embeddings

```json
{
  "user_id": "soham",
  "cuisine_preferences": "loves spicy Asian food, Thai and Japanese, occasionally Mexican",
  "dietary_restrictions": ["no shellfish"],
  "avg_meal_budget": 14.5,
  "price_sensitivity": "moderate",
  "location_history": ["Stanford campus", "Palo Alto downtown"]
}
```

Uses `semantic_text` field type with Jina embeddings — auto-generates vectors at index time.

**2. Order History Index** — past orders with structured + semantic fields

```json
{
  "user_id": "soham",
  "item": "Chicken Burrito",
  "restaurant": "Coupa Cafe",
  "platform": "DoorDash",
  "price": 11.5,
  "timestamp": "2026-02-14T12:30:00Z",
  "rating": 4,
  "description": "grilled chicken, black beans, rice, guacamole, flour tortilla"
}
```

Supports ES|QL analytics: "what's my average Friday lunch price?", "most ordered cuisine this month?"

**3. Restaurant/Menu Index** — scraped via Bright Data, embedded via Jina

```json
{
  "restaurant": "Marufuku Ramen",
  "platform": "DoorDash",
  "item": "Tonkotsu Ramen",
  "price": 13.5,
  "description": "rich pork bone broth, chashu, soft-boiled egg, noodles",
  "location": "Palo Alto, CA",
  "last_scraped": "2026-02-14T10:00:00Z"
}
```

Enables hybrid search: keyword filters (price < $15) + vector similarity ("something warm and savory like ramen").

### How It Powers Recommendations

- **"Order my usual"** → ES|QL query: top 3 items by frequency from order history
- **"Something cheap"** → hybrid: preference vectors + price filter < $10
- **"Something like last time but spicier"** → vector similarity on last order description + keyword boost for "spicy"
- **"I'm tired"** → (stretch) wearable data + semantic match on comfort foods

### Prize Fit: Elastic

- **JINA for embeddings** → native via `semantic_text` field (Elastic acquired Jina Oct 2025)
- **Agent Builder** → define agent tools that query each index
- **Elastic Workflows** → orchestrate multi-step: interpret input → search prefs → find menus → compare → order
- **Elastic Cloud** → serverless, 14-day free trial, no cluster management

---

## Fetch.ai Integration

Fetch.ai is NOT the LLM — it's a gateway that makes VoiceCart discoverable on the agent network and enables monetization.

### Architecture

```
                    ┌─────────────────────────────────┐
                    │         ASI:One / Agentverse     │
                    │    (agent discovery & routing)    │
                    └──────────┬──────────────────────┘
                               │ Chat Protocol
                               ▼
                    ┌─────────────────────────────────┐
                    │   Fetch.ai Gateway Agent         │
                    │   (uAgent with mailbox)           │
                    │                                   │
                    │   - Chat Protocol (ASI:One)       │
                    │   - Payment Protocol ($1/order)   │
                    │   - Routes to Claude backend      │
                    └──────────┬──────────────────────┘
                               │ HTTP
                               ▼
                    ┌─────────────────────────────────┐
                    │   Existing VoiceCart Stack        │
                    │   ElevenLabs + Claude + MCPs      │
                    └─────────────────────────────────┘
```

### What We Implement

1. **Chat Protocol** — so ASI:One users can query our agent ("order me food near Stanford")
2. **Payment Protocol** — agent charges $1 USDC service fee per order, then uses Visa to pay the merchant
3. **Multi-agent architecture** — Orchestrator + Search + Compare + Payment agents via Bureau (targets $1,500 multi-agent sub-prize)
4. **Optimized README** — with Innovation Lab badge, `<description>`, `<use_cases>`, `<payload_requirements>` for ASI:One discovery

### Monetization Model (for Fetch.ai prize)

| Feature                    | Price   | Protocol                  |
| -------------------------- | ------- | ------------------------- |
| Search/browse products     | Free    | Chat Protocol only        |
| Price comparison           | Free    | Chat Protocol only        |
| Place order                | $1 USDC | Fetch.ai Payment Protocol |
| Premium recs (with memory) | $2 USDC | Fetch.ai Payment Protocol |

This is complementary to Visa — Fetch.ai Payment = service fee for using the agent, Visa = paying the merchant.

### Setup

```bash
pip install uagents uagents-core
# Create agent with mailbox=True, publish_agent_details=True
# Implement chat_protocol_spec + payment_protocol_spec
# Register on Agentverse, verify on ASI:One
```

---

## Bright Data Integration

Bright Data is the **real-time intelligence layer** — it gathers restaurant data, reviews, and clinical evidence to power smarter recommendations. It does NOT place orders (MCPs handle that).

### What We Use

**Free tier (5,000 requests/month — more than enough for hackathon):**

- `scrape_as_markdown` — scrape Yelp, Google Maps, restaurant sites → clean markdown
- `search_engine` — find restaurants near a location, search clinical nutrition studies
- `scrape_batch` — scrape up to 10 pages in parallel

### Use Case 1: Smart Recommendations — Restaurant/Menu Discovery

```
User: "Recommend food near Stanford"
    ↓
search_engine: "best restaurants near Stanford delivery"
    ↓ returns Yelp/Google Maps URLs
scrape_as_markdown: yelp.com/biz/marufuku-ramen-palo-alto
    ↓ returns menu items, prices, ratings, reviews
Parse → Index into Elasticsearch (restaurant-menus index)
    ↓
Claude reasons over indexed data → recommends
```

- **Real-time data** — not a static database, always fresh
- **Quality signal** — Yelp ratings + reviews inform recommendations, not just price
- **Location-agnostic** — works for ANY location, not locked to one platform's API
- **Feeds Elasticsearch** — hybrid search over scraped descriptions (vector) + price/rating filters (keyword)

### Use Case 2: Clinical Evidence for Health-Aware Recs (Stretch)

If wearable integration is built, Bright Data scrapes nutrition evidence to back recommendations:

```
User has low sleep (from Apple Watch)
    ↓
search_engine: "magnesium rich foods improve sleep quality pubmed"
    ↓ returns PubMed/Google Scholar URLs
scrape_as_markdown: pubmed.ncbi.nlm.nih.gov/PMC8053283
    ↓ returns study abstract + findings
Claude cites it: "Salmon poke bowl — rich in magnesium.
  Evidence: Arabiat et al. 2021 found Mg supplementation
  improved sleep quality (PMC8053283)"
```

Can also scrape **USDA FoodData Central** for actual nutrient breakdowns per menu item.

### Role in Architecture

| Layer            | Tool                  | What It Does                                       |
| ---------------- | --------------------- | -------------------------------------------------- |
| **Intelligence** | Bright Data           | Scrapes menus, reviews, ratings, clinical evidence |
| **Memory**       | Elasticsearch + Jina  | Indexes scraped data, enables semantic search      |
| **Reasoning**    | Claude Agent SDK      | Decides what to recommend based on indexed data    |
| **Ordering**     | DoorDash/Shopify MCPs | Actually places the order                          |
| **Payment**      | Visa MCP              | Pays the merchant                                  |

### Setup

```json
{
  "mcpServers": {
    "Bright Data": {
      "command": "npx",
      "args": ["@brightdata/mcp"],
      "env": { "API_TOKEN": "<token>" }
    }
  }
}
```

---

## Poke Integration

**Confirmed: Poke is text-only** (no voice). VoiceCart needs a text fallback mode for Poke distribution.

### How It Works

1. Run `npx poke` to turn VoiceCart into an MCP recipe
2. Deploy and distribute via Poke's Kitchen
3. Users text Poke → access VoiceCart in **text mode** → order via text conversation
4. Poke pays $1 per new user onboarded through our recipe

### Text Fallback Mode

Since Poke is text-only, we need a parallel text UX alongside voice:

- Same Claude Agent SDK backend, same MCPs, same Elasticsearch memory
- Input: user texts "order ramen" instead of speaking it
- Output: text responses + product card links instead of voice + generative UI
- This is essentially the agent without the ElevenLabs voice layer — the core logic is identical
- **Bonus:** text fallback also enables SMS/WhatsApp distribution later

### Why It Fits

- VoiceCart becomes accessible via text (not just voice web app) — broader reach
- Distribution channel beyond our own app
- Easy integration: `npx poke` wraps the project
- Text mode proves VoiceCart's value isn't locked to voice — the AGENT is the product, voice is just one interface

---

## Wearable Integration (Stretch Goal)

If time permits, layer in health context for Mode 2 recommendations. Unlocks Healthcare ($4K), OpenEvidence (Watches), and Zingage (AirPods Max).

| Wearable Signal       | Recommendation Impact                         | Evidence                            |
| --------------------- | --------------------------------------------- | ----------------------------------- |
| Poor sleep (< 6 hrs)  | Magnesium-rich foods, avoid caffeine          | Arabiat et al. 2021 (PMC8053283)    |
| High stress (low HRV) | Anti-inflammatory foods (Mediterranean-style) | PREDIMED trial (n=7,447)            |
| Post-workout          | High protein + carbs recovery meal            | ISSN Position Stand (PMC5596471)    |
| High activity day     | Larger portions, more calories                | Directional guidance from step data |

This transforms vague prompts:

> User: "I'm hungry, what should I get?"
> Agent (without wearable): "Based on your location and past orders, how about ramen from Marufuku?"
> Agent (with wearable): "You slept 4 hours and have high stress — something anti-inflammatory would help. How about a salmon poke bowl from Oren's? It's $12 on DoorDash and rich in omega-3s."

---

## Demo Flow (5 min pitch)

1. **Hook (30s):** "Shopping is broken. 6 steps to order a Red Bull. We fixed it." Show the voice interface.

2. **The Race (90s):** Split screen — left side: someone manually ordering on DoorDash (open app, search, scroll, add to cart, checkout, enter payment). Right side: "Order me a Red Bull." Agent finds it, compares prices across platforms, orders cheapest, Visa pays. Done in 8 seconds. "We're 10x faster."

3. **The Smart Rec (60s):** "I'm in Palo Alto, hungry, recommend something." Agent checks Elasticsearch memory (knows you like Asian food under $15), shows 3 restaurant options as generative UI cards with prices from different platforms. "Ramen from Marufuku — $13.50 on DoorDash, $15.20 on Uber Eats. Want me to order the cheaper one?" "Yes." Done.

4. **The Plug-in (60s):** "This works with ANY platform." Show adding a new MCP in 3 lines of config. For platforms without MCPs, Bright Data scrapes live data. "DoorDash, Instacart, Uber Eats, Shopify, Grab — one voice, every store."

5. **Close (30s):** "Universal voice commerce. Any platform. One agent. Your voice is the new shopping cart." Show ASI:One discovering the agent via Fetch.ai.

---

## Prize Mapping (Final 10 + 4 Auto)

### Auto-Entered (free, don't count toward 10)

| Prize                    | Value                | Fit                                   |
| ------------------------ | -------------------- | ------------------------------------- |
| Grand Prize              | $12K / $8K / iPhones | MODERATE — depends on execution       |
| Most Creative            | DJ controller        | MODERATE                              |
| Most Impactful           | JBL speaker          | WEAK — commerce ≠ societal impact     |
| Most Technically Complex | DJI Flip             | MODERATE — multi-MCP + voice + memory |

### Final 10 Opt-In Picks

| Rank | Prize                                              | Value                | Cash?    | Effort  | What We Integrate                                                                                                                                                                                          |
| ---- | -------------------------------------------------- | -------------------- | -------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| 1    | **Visa — Future of Commerce**                      | $10,000              | YES      | Core    | Visa MCP for tokenized agent payments + budget guardrails. Every order flows through Visa.                                                                                                                 |
| 2    | **Fetch.ai — AI Agents on Agentverse**             | $2,500-$5,000        | YES      | ~4 hrs  | uAgents gateway with Chat Protocol + Payment Protocol. Multi-agent workflow (Orchestrator → Search → Compare → Payment). Registered on Agentverse, discoverable on ASI:One. $1 USDC service fee per order. |
| 3    | **Elastic — Best Agentic System on Elasticsearch** | $2,000-$3,000        | YES      | ~5 hrs  | 3 indices (user context, order history, restaurant menus) on Elastic Cloud. Jina embeddings via `semantic_text`. Hybrid search (keyword + vector). ES                                                      | QL analytics. Agent Builder with tools. |
| 4    | **Vercel — Best Deployed on Vercel**               | $2,000 + credits     | YES      | 0 hrs   | Next.js 14 app deployed on Vercel. Free money — doing this regardless.                                                                                                                                     |
| 5    | **Anthropic — Best Use of Claude Agent SDK**       | $2,500 credits       | Credits  | 0 hrs   | Claude is the reasoning brain. Multi-tool orchestration across commerce MCPs, payments, memory.                                                                                                            |
| 6    | **Poke — Build with Poke**                         | iPhones + $1/user    | Mixed    | ~2 hrs  | `npx poke` wraps VoiceCart as MCP recipe. Distribute via Poke Kitchen. Text-based access to VoiceCart.                                                                                                     |
| 7    | **Bright Data — Best AI-Powered Web Data Hack**    | $500 + $1.5K credits | Mixed    | ~2 hrs  | Bright Data MCP (`@brightdata/mcp`) as the web search layer — discovers restaurants, scrapes reviews/menus, searches clinical nutrition evidence. All data feeds into Elasticsearch for semantic search.   |
| 8    | **Healthcare Track**                               | $4,000 + interview   | YES      | Stretch | Wearable data (sleep, HRV, activity) → health-aware food recommendations with clinical evidence.                                                                                                           |
| 9    | **OpenEvidence — Best Use of Clinical Info**       | 4x Apple Watches     | Hardware | Stretch | Clinical nutrition citations (Arabiat 2021, PREDIMED, ISSN) backing food recommendations based on wearable signals.                                                                                        |
| 10   | **Decagon — Best Conversational Assistant**        | Switch 2 + interview | Hardware | ~1 hr   | Voice commerce IS a conversational assistant. Understands context, takes turns, completes tasks. Just apply and demo.                                                                                      |

### Prize Value Summary

| Scenario                     | Cash  | Total Value |
| ---------------------------- | ----- | ----------- |
| **Core prizes only** (1-7)   | ~$17K | ~$23K+      |
| **With stretch goals** (8-9) | ~$21K | ~$31K+      |
| **Full sweep**               | ~$21K | ~$35K+      |

### Data Pipeline Across Sponsors

Every sponsor connects to the next:

```
Bright Data searches the web (restaurants, reviews, clinical evidence)
    → Elasticsearch indexes with Jina embeddings (semantic memory)
    → Claude Agent SDK reasons + selects best option
    → DoorDash/Shopify MCP places the order
    → Visa MCP pays the merchant
    → Fetch.ai gateway makes it discoverable + monetized
    → Vercel hosts the frontend
    → Poke wraps it as a text-based MCP recipe
```

---

## Implementation Plan

### Phase 1: Foundation (Hours 0-6)

- Set up Next.js 14 project with ElevenLabs Conversational AI
- Set up ElevenLabs agent with custom persona (swap Gemini for Claude if possible)
- Swap Shopify MCP for DoorDash MCP
- Get basic voice → product search → display working
- Set up Vercel deployment
- Set up Elastic Cloud (free trial) + define 3 indices

**Checkpoint:** Say "order ramen" → see product cards from DoorDash

### Phase 2: Multi-MCP + Payments (Hours 6-14)

- Integrate Bright Data MCP for scraping additional platforms
- Price comparison logic in Claude agent (query multiple sources, rank by price/ETA)
- Visa MCP integration for agent payments
- Budget guardrails ("daily spending limit: $50")
- Generative UI showing price comparison cards across platforms
- Index scraped data into Elasticsearch

**Checkpoint:** "Order Red Bull" → compares DoorDash vs scraped Uber Eats prices → orders cheapest → Visa pays

### Phase 3: Context Layer (Hours 14-20)

- Elasticsearch semantic search: Jina embeddings on user preferences + order history
- Hybrid search for recommendations (keyword + vector)
- Location-aware recommendations (Browser Geolocation API)
- Smart recommendation mode for vague prompts
- "Order my usual" / "Something cheap" / "Something like last time but spicier"
- Fetch.ai gateway agent: Chat Protocol + Payment Protocol + Agentverse registration

**Checkpoint:** "Recommend something" → Elasticsearch finds your preferences → personalized suggestions. Agent discoverable on ASI:One.

### Phase 4: Stretch + Polish (Hours 20-28)

- Wearable data integration (unlocks Healthcare + OpenEvidence + Zingage)
- Poke integration (`npx poke` wrap)
- Fetch.ai multi-agent workflow (Orchestrator + Search + Compare + Payment)
- UI polish, demo rehearsal
- Record backup demo video at hour 24

### Phase 5: Demo Day (Hours 28-30)

- Final rehearsal x3
- Devpost submission with all 10 prize categories selected
- Backup video ready

---

## Critical Rules

1. **Phase 1 MUST work before Phase 2.** Voice → search → display is the foundation.
2. **Visa integration is the #1 priority in Phase 2.** Without payment, there's no commerce.
3. **Elasticsearch is the #1 priority in Phase 3.** Without memory, recommendations are generic.
4. **Record a backup demo video at hour 24.** If everything breaks after that, you still have a video.
5. **If behind at hour 20, skip Phase 4 entirely.** A polished Phase 3 beats a broken Phase 4.
6. **Don't overclaim on wearable data.** Frame as "evidence-based dietary pattern matching" not "your watch prescribes food."

---

## API / MCP Contracts

### DoorDash MCP

```
Tool: search_restaurants
Input: { query: "ramen", location: "Palo Alto, CA", sort_by: "price" }
Output: { restaurants: [{ name, items: [{ name, price, calories }], eta, delivery_fee }] }

Tool: place_order
Input: { restaurant_id, items: [{ id, quantity }], payment_token }
Output: { order_id, total, eta, status }
```

### Visa Agent Payment MCP

```
Tool: create_payment
Input: { amount: 13.50, merchant: "DoorDash", category: "food_delivery" }
Output: { transaction_id, status, budget_remaining, daily_spend }

Tool: check_budget
Input: { category: "food_delivery" }
Output: { daily_limit: 50, spent_today: 13.50, remaining: 36.50 }
```

### Bright Data MCP (Web Search Layer)

```
# Discover restaurants near a location
Tool: search_engine
Input: { query: "best ramen restaurants near Stanford Palo Alto", engine: "google" }
Output: { results: [{ title, url, description }] }

# Scrape restaurant details, menus, reviews from Yelp/Google Maps
Tool: scrape_as_markdown
Input: { url: "https://www.yelp.com/biz/marufuku-ramen-palo-alto" }
Output: { markdown: "## Marufuku Ramen\n⭐ 4.5 (1,200 reviews)\n- Tonkotsu Ramen $13.50\n- Spicy Miso $14.00..." }

# Search clinical evidence for health-aware recs (stretch)
Tool: search_engine
Input: { query: "magnesium rich foods improve sleep quality site:pubmed.ncbi.nlm.nih.gov", engine: "google" }
Output: { results: [{ title: "Arabiat et al. 2021", url: "pubmed.ncbi.nlm.nih.gov/PMC8053283", description: "..." }] }

# Scrape clinical paper abstract
Tool: scrape_as_markdown
Input: { url: "https://pubmed.ncbi.nlm.nih.gov/PMC8053283/" }
Output: { markdown: "## The Effect of Magnesium Supplementation on Sleep Quality..." }
```

### Elasticsearch Queries

```
# Semantic search for preferences
POST /user-context/_search
{ "query": { "semantic": { "field": "preferences_embedding", "query": "spicy Asian food under $15" } } }

# Hybrid search for menu matching
POST /restaurant-menus/_search
{ "query": { "bool": {
  "must": [
    { "semantic": { "field": "description_embedding", "query": "warm savory noodle soup" } },
    { "range": { "price": { "lte": 15 } } }
  ]
} } }

# ES|QL analytics
POST /_query
{ "query": "FROM order-history | WHERE user_id == 'soham' | STATS avg_price = AVG(price) BY day_of_week" }
```

### Fetch.ai Chat Protocol

```python
# Gateway agent receives ChatMessage from ASI:One
@chat_proto.on_message(ChatMessage)
async def handle(ctx, sender, msg):
    text = extract_text(msg)
    result = await forward_to_claude_backend(text)
    await ctx.send(sender, ChatMessage(content=[TextContent(text=result)]))

# Payment: charge $1 USDC per order
await ctx.send(buyer, RequestPayment(
    accepted_funds=[Funds(amount="1.00", currency="USDC")],
    description="VoiceCart order processing fee"
))
```

---

## Open Questions

- [ ] Does DoorDash have a public MCP, or do we use Bright Data to scrape it?
- [ ] ElevenLabs free tier limits — how many minutes of voice per day?
- [ ] Can we use Claude as the LLM inside ElevenLabs agent, or is it locked to Gemini/GPT?
- [ ] Visa MCP availability — is it live at TreeHacks or do we simulate?
- [ ] Do we need a mobile-optimized UI or is desktop-only fine for demo?
- [ ] Elastic Cloud — serverless or managed? (serverless is simpler for hackathon)
- [ ] Fetch.ai — do we need FET tokens in wallet for testing, or is testnet sufficient?
