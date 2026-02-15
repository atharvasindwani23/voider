import { NextRequest, NextResponse } from "next/server";

export const revalidate = 0;

// Backend API URL - defaults to localhost for development
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

interface LocationData {
  user_id: string;
  latitude: number;
  longitude: number;
  accuracy?: number;
  city?: string;
  region?: string;
  country?: string;
  formatted_address?: string;
}

export async function POST(request: NextRequest) {
  try {
    const body: LocationData = await request.json();

    // Validate required fields
    if (!body.user_id || body.latitude === undefined || body.longitude === undefined) {
      return NextResponse.json(
        { error: "Missing required fields: user_id, latitude, longitude" },
        { status: 400 }
      );
    }

    console.log("Storing location for user:", body.user_id, {
      latitude: body.latitude,
      longitude: body.longitude,
      city: body.city,
    });

    // Forward to backend memory API
    const response = await fetch(`${BACKEND_URL}/memory/location`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      console.error("Backend error storing location:", errorData);
      return NextResponse.json(
        { error: "Failed to store location", details: errorData },
        { status: response.status }
      );
    }

    const data = await response.json();
    console.log("Location stored successfully:", data);

    return NextResponse.json(data);
  } catch (error) {
    console.error("Error in location API route:", error);
    return NextResponse.json(
      {
        error: "Internal server error",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const userId = searchParams.get("user_id");

    if (!userId) {
      return NextResponse.json(
        { error: "Missing required parameter: user_id" },
        { status: 400 }
      );
    }

    // Forward to backend memory API
    const response = await fetch(`${BACKEND_URL}/memory/location/${userId}`, {
      method: "GET",
      headers: {
        "Content-Type": "application/json",
      },
    });

    if (!response.ok) {
      if (response.status === 404) {
        return NextResponse.json(
          { error: "No location found for user" },
          { status: 404 }
        );
      }
      const errorData = await response.json().catch(() => ({}));
      return NextResponse.json(
        { error: "Failed to get location", details: errorData },
        { status: response.status }
      );
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error("Error in location API route:", error);
    return NextResponse.json(
      {
        error: "Internal server error",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}
