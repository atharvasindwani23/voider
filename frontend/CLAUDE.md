# VoiceCart — Technical Documentation

## Project Overview
VoiceCart is a Next.js 14 voice-first agentic commerce application. Users speak to order food and products — the agent searches across multiple delivery platforms via MCP, compares prices, and places orders with Visa payment.

## Tech Stack
- **Framework**: Next.js 14.2.16 (React 18, App Router)
- **Language**: TypeScript
- **Styling**: Tailwind CSS + Framer Motion
- **UI Components**: Radix UI / shadcn/ui
- **Voice AI**: ElevenLabs Conversational AI (WebRTC)
- **Agent LLM**: Claude (Anthropic)
- **MCP Integration**: @mcp-ui/client for product card rendering
- **Deployment**: Vercel

## Project Structure

### Core Directories
- `/app` — Next.js App Router pages and API routes
- `/components` — React components (main app + shadcn/ui library)
- `/hooks` — Custom React hooks
- `/lib` — Utility functions
- `/public` — Static assets
- `/elevenlabs-agent` — Agent configuration files

### Key Files
- `app/page.tsx` — Landing page, renders ConversationalCommerce
- `app/layout.tsx` — Root layout with metadata
- `components/ConversationalCommerce.tsx` — Main orchestrator (voice + UI + MCP)
- `components/Orb.tsx` — Animated voice visualization
- `components/logos.tsx` — VoiceCart and GitHub logos
- `app/api/webrtc-token/route.ts` — ElevenLabs WebRTC token generation
- `elevenlabs-agent/agent_configs/voicecart_agent.json` — Agent persona and LLM config

## Application Flow

### Three View States
1. **Initial** — Landing with "Start Shopping" button
2. **Listening** — Animated orb, voice interaction active
3. **Results** — Compact header + horizontally scrollable product cards

### Voice Conversation Flow
1. User clicks "Start Shopping" → terms consent → microphone permission
2. Frontend fetches WebRTC token from `/api/webrtc-token`
3. ElevenLabs WebRTC connection established
4. Agent greets user, listens for requests
5. Agent calls MCP tools to search platforms
6. MCP resources rendered as product cards via UIResourceRenderer
7. User can interact with cards or continue voice conversation

### Client Tools
- `redirect_to_checkout` — Opens checkout URL in new tab
- `place_order` — Places order on selected platform (Visa payment in Phase 2)

## API Routes

### POST /api/webrtc-token
- Generates ElevenLabs WebRTC conversation token
- Falls back to demo mode if env vars missing
- Returns `{ conversationToken, isDemo }`

### GET /api/test-env
- Returns environment variable presence checks for debugging

## Environment Variables
```
ELEVENLABS_API_KEY — Required for voice agent
AGENT_ID — Required for voice agent
ANTHROPIC_API_KEY — Future: Claude Agent SDK
ELASTICSEARCH_URL — Future: context memory
ELASTICSEARCH_API_KEY — Future: context memory
BRIGHT_DATA_API_TOKEN — Future: web scraping
VISA_MCP_TOKEN — Future: agent payments
```

## Agent Configuration
Located at `elevenlabs-agent/agent_configs/voicecart_agent.json`:
- **LLM**: Claude (claude-3-5-sonnet)
- **Voice**: Jessica (eleven_turbo_v2)
- **Persona**: VoiceCart — concise, action-oriented food/product ordering agent
- **First message**: "Hey! I'm VoiceCart. Tell me what you want to order..."
- **Two modes**: Direct orders (specific requests) and Smart recommendations (vague requests)

## Development
```bash
pnpm install    # Install dependencies
pnpm dev        # Start dev server (localhost:3000)
pnpm build      # Production build
pnpm lint       # ESLint
```
