# VoiceCart — Voice-First Agentic Commerce

> **Talk to buy anything. Your AI shopping agent understands you, finds it, and pays for it.**

A voice-first universal shopping agent that orders from any platform through pluggable MCPs and pays autonomously via Visa. Built for TreeHacks 2026.

## Features

- **Voice-First Shopping** — Talk to order. No typing, no browsing, no app-switching.
- **Multi-Platform** — DoorDash, Instacart, Uber Eats, Shopify — all behind one voice interface via MCPs.
- **Price Comparison** — Automatically compares prices across platforms and finds the best deal.
- **Agent Payments** — Visa agent payment protocol with tokenized credentials and spending guardrails.
- **Context-Aware** — Remembers your preferences via Elasticsearch + Jina embeddings.

## Tech Stack

- **Frontend**: Next.js 14, React 18, TypeScript, Tailwind CSS, Framer Motion
- **Voice AI**: ElevenLabs Conversational AI (WebRTC)
- **Agent Brain**: Claude (Anthropic)
- **Commerce**: Pluggable MCP architecture (DoorDash, Shopify, etc.)
- **Payments**: Visa Agent Payment Protocol
- **Memory**: Elasticsearch Cloud + Jina embeddings
- **Deployment**: Vercel

## Setup

### 1. Install Dependencies

```bash
pnpm install
```

### 2. Configure Environment

Create `.env.local`:

```env
ELEVENLABS_API_KEY=your_api_key
AGENT_ID=your_agent_id
```

### 3. Configure ElevenLabs Agent

1. Create a new agent in your [ElevenLabs Dashboard](https://elevenlabs.io/agents)
2. Set LLM to Claude
3. Add MCP server integrations for your commerce platforms
4. Copy the Agent ID

### 4. Run

```bash
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000).

## Architecture

```
User Voice Input
    |
    v
ElevenLabs Voice Agent (WebRTC)
    |
    v
Claude (reasoning brain)
    |
    ├── DoorDash MCP ──────── food delivery
    ├── Shopify MCP ───────── general shopping
    ├── Bright Data MCP ───── web search
    ├── Visa MCP ──────────── payments
    ├── Elasticsearch ─────── context memory
    └── Location API ──────── nearby results
    |
    v
MCP-UI Renderer → Product Cards
    |
    v
Voice Response + Visual Confirmation
```

## Development

```bash
pnpm dev      # Development server
pnpm build    # Production build
pnpm start    # Production server
pnpm lint     # Lint checks
```

## License

MIT
