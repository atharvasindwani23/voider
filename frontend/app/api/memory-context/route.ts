import { NextRequest, NextResponse } from "next/server";

export const revalidate = 0;

// Backend API URL - defaults to localhost for development
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const userId = searchParams.get("user_id");
    const query = searchParams.get("query") || "shopping preferences";

    if (!userId) {
      return NextResponse.json(
        { error: "Missing required parameter: user_id" },
        { status: 400 }
      );
    }

    console.log("Fetching memory context for user:", userId, "query:", query);

    // Fetch user context from backend memory API
    const response = await fetch(
      `${BACKEND_URL}/memory/context?user_id=${encodeURIComponent(userId)}&query=${encodeURIComponent(query)}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
      }
    );

    if (!response.ok) {
      // If no context found, return empty context (not an error)
      if (response.status === 404) {
        return NextResponse.json({
          user_id: userId,
          profile: null,
          relevant_memories: [],
          recent_orders: [],
          favorite_items: [],
          context_summary: "",
        });
      }
      
      const errorData = await response.json().catch(() => ({}));
      console.error("Backend error fetching context:", errorData);
      return NextResponse.json(
        { error: "Failed to fetch context", details: errorData },
        { status: response.status }
      );
    }

    const contextData = await response.json();
    
    // Build a natural language summary for the agent
    const contextSummary = buildContextSummary(contextData);
    
    console.log("Memory context retrieved:", {
      memoriesCount: contextData.relevant_memories?.length || 0,
      ordersCount: contextData.recent_orders?.length || 0,
      favoritesCount: contextData.favorite_items?.length || 0,
    });

    return NextResponse.json({
      ...contextData,
      context_summary: contextSummary,
    });
  } catch (error) {
    console.error("Error in memory context API route:", error);
    return NextResponse.json(
      {
        error: "Internal server error",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}

/**
 * Build a natural language summary of user context for the agent
 */
function buildContextSummary(context: {
  user_id: string;
  profile?: {
    name?: string;
    default_address?: string;
    cuisine_preferences?: string[];
    dietary_restrictions?: string[];
    avg_meal_budget?: number;
    price_sensitivity?: string;
  } | null;
  relevant_memories?: Array<{
    content: string;
    type: string;
    metadata?: Record<string, unknown>;
    score: number;
  }>;
  recent_orders?: Array<{
    order_summary?: string;
    total?: number;
    platform?: string;
    restaurant?: string;
  }>;
  favorite_items?: Array<{
    name: string;
    frequency: number;
    avg_price?: number;
    restaurant?: string;
  }>;
}): string {
  const parts: string[] = [];

  // Profile information
  if (context.profile) {
    const profile = context.profile;
    
    if (profile.name) {
      parts.push(`User's name is ${profile.name}.`);
    }
    
    if (profile.dietary_restrictions && profile.dietary_restrictions.length > 0) {
      parts.push(`Dietary restrictions: ${profile.dietary_restrictions.join(", ")}.`);
    }
    
    if (profile.cuisine_preferences && profile.cuisine_preferences.length > 0) {
      parts.push(`Cuisine preferences: ${profile.cuisine_preferences.join(", ")}.`);
    }
    
    if (profile.avg_meal_budget) {
      parts.push(`Typical meal budget: $${profile.avg_meal_budget}.`);
    }
    
    if (profile.price_sensitivity && profile.price_sensitivity !== "moderate") {
      parts.push(`Price sensitivity: ${profile.price_sensitivity}.`);
    }
  }

  // Relevant memories (most important for personalization)
  if (context.relevant_memories && context.relevant_memories.length > 0) {
    // Take top 15 most relevant memories
    const topMemories = context.relevant_memories
      .slice(0, 15)
      .map(m => m.content);
    
    if (topMemories.length > 0) {
      parts.push(`Relevant user information: ${topMemories.join(" ")}`);
    }
  }

  // Favorite items
  if (context.favorite_items && context.favorite_items.length > 0) {
    const favorites = context.favorite_items
      .slice(0, 3)
      .map(f => f.name)
      .join(", ");
    parts.push(`Frequently ordered items: ${favorites}.`);
  }

  // Recent orders (brief mention)
  if (context.recent_orders && context.recent_orders.length > 0) {
    const lastOrder = context.recent_orders[0];
    if (lastOrder.order_summary) {
      parts.push(`Most recent order: ${lastOrder.order_summary}.`);
    }
  }

  return parts.join(" ");
}
