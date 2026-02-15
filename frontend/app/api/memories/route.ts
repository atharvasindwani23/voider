import { NextRequest, NextResponse } from "next/server";

export const revalidate = 0;

// Backend API URL - defaults to localhost for development
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

type MemoryType =
  | "preference"
  | "order"
  | "address"
  | "payment"
  | "dietary"
  | "favorite"
  | "general"
  | "location";

interface CreateMemoryBody {
  user_id: string;
  content: string;
  memory_type?: MemoryType;
  metadata?: Record<string, unknown>;
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as CreateMemoryBody;

    if (!body.user_id || !body.content) {
      return NextResponse.json(
        { error: "Missing required fields: user_id, content" },
        { status: 400 }
      );
    }

    const response = await fetch(`${BACKEND_URL}/memory/memories/create`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: body.user_id,
        content: body.content,
        memory_type: body.memory_type ?? "general",
        metadata: body.metadata ?? {},
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return NextResponse.json(
        { error: "Failed to create memory", details: errorData },
        { status: response.status }
      );
    }

    return NextResponse.json(await response.json());
  } catch (error) {
    return NextResponse.json(
      {
        error: "Internal server error",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}

