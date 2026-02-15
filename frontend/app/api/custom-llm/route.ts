import Anthropic from "@anthropic-ai/sdk";

export async function POST(request: Request) {
  try {
    // Get API key from ElevenLabs secret header, or fall back to env var
    const authHeader = request.headers.get("authorization");
    const apiKey =
      (authHeader?.startsWith("Bearer ") ? authHeader.slice(7) : null) ||
      request.headers.get("x-api-key") ||
      process.env.ANTHROPIC_API_KEY;

    if (!apiKey) {
      return new Response(
        JSON.stringify({ error: "No Anthropic API key provided" }),
        { status: 401, headers: { "Content-Type": "application/json" } }
      );
    }

    const anthropic = new Anthropic({ apiKey });

    const body = await request.json();

    // ElevenLabs sends OpenAI-compatible format
    const { messages, model, temperature, max_tokens } = body;

    // Separate system message from conversation messages
    let systemPrompt = "";
    const conversationMessages: { role: "user" | "assistant"; content: string }[] = [];

    for (const msg of messages) {
      if (msg.role === "system") {
        systemPrompt += (systemPrompt ? "\n\n" : "") + msg.content;
      } else if (msg.role === "user" || msg.role === "assistant") {
        conversationMessages.push({
          role: msg.role,
          content: typeof msg.content === "string" ? msg.content : JSON.stringify(msg.content),
        });
      }
    }

    // Ensure conversation starts with a user message (Anthropic requirement)
    if (conversationMessages.length === 0 || conversationMessages[0].role !== "user") {
      conversationMessages.unshift({ role: "user", content: "Hello" });
    }

    // Use model from request or default to Claude Sonnet
    const claudeModel = model || "claude-sonnet-4-5-20250929";

    // Stream response from Anthropic
    const stream = await anthropic.messages.stream({
      model: claudeModel,
      max_tokens: max_tokens && max_tokens > 0 ? max_tokens : 1024,
      temperature: temperature ?? 0.5,
      system: systemPrompt || undefined,
      messages: conversationMessages,
    });

    // Convert to OpenAI SSE streaming format that ElevenLabs expects
    const encoder = new TextEncoder();
    const readable = new ReadableStream({
      async start(controller) {
        try {
          for await (const event of stream) {
            if (event.type === "content_block_delta" && event.delta.type === "text_delta") {
              const chunk = {
                id: `chatcmpl-${Date.now()}`,
                object: "chat.completion.chunk",
                created: Math.floor(Date.now() / 1000),
                model: claudeModel,
                choices: [
                  {
                    index: 0,
                    delta: { content: event.delta.text },
                    finish_reason: null,
                  },
                ],
              };
              controller.enqueue(
                encoder.encode(`data: ${JSON.stringify(chunk)}\n\n`)
              );
            }
          }

          // Send final chunk
          const finalChunk = {
            id: `chatcmpl-${Date.now()}`,
            object: "chat.completion.chunk",
            created: Math.floor(Date.now() / 1000),
            model: claudeModel,
            choices: [
              {
                index: 0,
                delta: {},
                finish_reason: "stop",
              },
            ],
          };
          controller.enqueue(
            encoder.encode(`data: ${JSON.stringify(finalChunk)}\n\n`)
          );
          controller.enqueue(encoder.encode("data: [DONE]\n\n"));
          controller.close();
        } catch (error) {
          console.error("Stream error:", error);
          controller.error(error);
        }
      },
    });

    return new Response(readable, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
      },
    });
  } catch (error) {
    console.error("Custom LLM error:", error);
    return new Response(
      JSON.stringify({ error: "Failed to process request" }),
      { status: 500, headers: { "Content-Type": "application/json" } }
    );
  }
}
