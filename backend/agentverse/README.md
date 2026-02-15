# VoiceCart - Agentverse Deployment

Voice-first agentic commerce agent for Fetch.ai Agentverse.

## Features

- **Chat Protocol**: Compatible with ASI:One for natural language interaction
- **Payment Protocol**: $1 USDC service fee per order via Fetch.ai payments
- **Multi-Platform Search**: DoorDash, Walmart, Amazon via Bright Data MCP
- **Price Comparison**: Automatically finds the best deals
- **ASI:One LLM**: Intelligent responses (optional)

## Quick Start

### 1. Install Dependencies

```bash
cd backend/agentverse
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

### 3. Run Locally

```bash
python app.py
```

The agent will start and display its address. Use the Agent Inspector link in the logs to connect to Agentverse.

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `AGENT_SEED_PHRASE` | Yes | Unique seed for agent identity |
| `ILABS_AGENTVERSE_API_KEY` | Yes | Agentverse API key for registration |
| `ASI_API_KEY` | No | ASI:One API key for intelligent responses |
| `BRIGHTDATA_TOKEN` | No | Bright Data token for live product search |
| `AGENT_PORT` | No | Port for agent (default: 8001) |

## Deploy on Render

### 1. Create Background Worker

1. Go to [render.com](https://render.com) and create a new **Background Worker**
2. Connect your GitHub repository
3. Configure:
   - **Environment**: Python
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python app.py`
   - **Working Directory**: `backend/agentverse`

### 2. Set Environment Variables

Add these in Render's Environment tab:
- `AGENT_SEED_PHRASE`
- `ILABS_AGENTVERSE_API_KEY`
- `ASI_API_KEY` (optional)
- `BRIGHTDATA_TOKEN` (optional)

### 3. Deploy

Click "Create Background Worker" and wait for deployment.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         ASI:One / User                          │
└─────────────────────────────────────────────────────────────────┘
                              │ Chat Protocol
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    VoiceCart Agent (app.py)                     │
│                                                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │ Chat Proto  │  │ Payment     │  │ Product Search          │ │
│  │ Handler     │  │ Protocol    │  │ (Bright Data + Mock)    │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ ASI:One LLM Integration (optional)                      │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│  Bright Data    │ │  ASI:One API    │ │  Agentverse     │
│  MCP            │ │  (LLM)          │ │  (Registration) │
└─────────────────┘ └─────────────────┘ └─────────────────┘
```

## Usage Examples

Once deployed, users can chat with VoiceCart on ASI:One:

- "Find me ramen"
- "Order a pizza"
- "I need headphones under $50"
- "What's the cheapest coffee nearby?"

## Pricing

| Feature | Price |
|---------|-------|
| Search & Browse | Free |
| Price Comparison | Free |
| Place Order | $1 USDC |

## Troubleshooting

### Agent not registering with Agentverse
- Verify `ILABS_AGENTVERSE_API_KEY` is set correctly
- Check Render logs for registration errors

### No product results
- Without `BRIGHTDATA_TOKEN`, the agent uses mock data
- Mock data includes: ramen, pizza, coffee, burrito, burger, sushi, poke, milk, headphones

### ASI:One responses not working
- Without `ASI_API_KEY`, the agent uses rule-based responses
- Rule-based responses still work well for common queries

## Built for TreeHacks 2026

VoiceCart is a voice-first agentic commerce platform that lets you order anything with just your voice.
