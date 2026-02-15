"use client";

import { ConversationButton } from "@/components/ConversationButton";
import { Orb } from "@/components/Orb";
import { useCallback, useState, useEffect, useRef } from "react";
import { useConversation } from "@elevenlabs/react";
import { cn } from "@/lib/utils";
import { UIResourceRenderer } from "@mcp-ui/client";
import { VoiceCartLogo, GithubLogo } from "@/components/logos";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { useRouter } from "next/navigation";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import {
  useGeolocation,
  getStoredLocationPermission,
  setStoredLocationPermission,
  getStoredLocation,
  setStoredLocation,
  type GeolocationPosition,
} from "@/hooks/use-geolocation";

async function requestMicrophonePermission(): Promise<MediaStream | null> {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    return stream;
  } catch (error) {
    console.error("Microphone permission denied:", error);
    return null;
  }
}

async function checkEnvironment() {
  try {
    const response = await fetch("/api/test-env");
    const data = await response.json();
    return data;
  } catch (error) {
    console.error("Error checking environment:", error);
    return null;
  }
}

// Generate or retrieve a persistent user ID
function getUserId(): string {
  if (typeof window === "undefined") return "anonymous";
  let userId = localStorage.getItem("voiceCartUserId");
  if (!userId) {
    userId = `user_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`;
    localStorage.setItem("voiceCartUserId", userId);
  }
  return userId;
}

// Store location in backend memory
async function storeLocationInMemory(
  position: GeolocationPosition,
  userId: string
): Promise<void> {
  try {
    // Try to get reverse geocoding info (optional enhancement)
    let locationInfo: {
      city?: string;
      region?: string;
      country?: string;
      formatted_address?: string;
    } = {};

    // Attempt reverse geocoding using a free service
    try {
      // Use zoom=18 for street-level accuracy, addressdetails=1 for full breakdown
      const geocodeResponse = await fetch(
        `https://nominatim.openstreetmap.org/reverse?format=json&lat=${position.latitude}&lon=${position.longitude}&zoom=18&addressdetails=1`,
        {
          headers: {
            "User-Agent": "VoiceCart/1.0",
          },
        }
      );
      if (geocodeResponse.ok) {
        const geocodeData = await geocodeResponse.json();
        const addr = geocodeData.address || {};
        
        // Try multiple fields for city name (Nominatim uses different fields depending on location)
        const city = addr.city || addr.town || addr.village || addr.municipality || 
                     addr.suburb || addr.neighbourhood || addr.hamlet || addr.locality;
        
        // Build a cleaner formatted address
        const addressParts = [
          addr.house_number,
          addr.road || addr.street,
          city,
          addr.state,
          addr.postcode,
        ].filter(Boolean);
        
        locationInfo = {
          city: city,
          region: addr.state,
          country: addr.country,
          formatted_address: addressParts.length > 0 ? addressParts.join(", ") : geocodeData.display_name,
        };
        
        console.log("Geocoded location:", locationInfo);
      }
    } catch (geocodeError) {
      console.log("Reverse geocoding failed, storing coordinates only:", geocodeError);
    }

    const response = await fetch("/api/location", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        user_id: userId,
        latitude: position.latitude,
        longitude: position.longitude,
        accuracy: position.accuracy,
        ...locationInfo,
      }),
    });

    if (!response.ok) {
      console.error("Failed to store location in memory:", await response.text());
    } else {
      const data = await response.json();
      console.log("Location stored in memory:", data);
    }
  } catch (error) {
    console.error("Error storing location in memory:", error);
  }
}

async function getConversationToken(): Promise<{
  conversationToken: string;
  isDemo?: boolean;
}> {
  try {
    console.log("Fetching conversation token...");
    const response = await fetch("/api/webrtc-token");

    if (!response.ok) {
      let errorData;
      try {
        errorData = await response.json();
      } catch {
        errorData = {
          error: `HTTP ${response.status}: ${response.statusText}`,
        };
      }
      throw new Error(
        errorData.details ||
          errorData.error ||
          `HTTP ${response.status}: ${response.statusText}`
      );
    }

    const data = await response.json();
    if (!data.conversationToken && !data.signedUrl) {
      throw new Error("No conversation token in response");
    }

    // Use conversationToken if available, fallback to signedUrl for backward compatibility
    const token = data.conversationToken || data.signedUrl;
    return { conversationToken: token, isDemo: data.isDemo };
  } catch (error) {
    console.error("Error in getConversationToken:", error);
    throw error;
  }
}

type ViewState = "initial" | "listening" | "results";

export function ConversationalCommerce() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [envStatus, setEnvStatus] = useState<any>(null);
  const [isDemoMode, setIsDemoMode] = useState(false);
  const [mcpToolResult, setMcpToolResult] = useState<any>(null);
  const [viewState, setViewState] = useState<ViewState>("initial");
  const productRefs = useRef<(HTMLDivElement | null)[]>([]);
  const [volumeLevel, setVolumeLevel] = useState(0);
  const [showTermsModal, setShowTermsModal] = useState(false);
  const [hasAgreedToTerms, setHasAgreedToTerms] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const [subtitleText, setSubtitleText] = useState("");

  // Location state
  const [showLocationModal, setShowLocationModal] = useState(false);
  const [locationRequested, setLocationRequested] = useState(false);
  const userIdRef = useRef<string>("");

  // Conversation turn tracking for memory storage
  const pendingUserMessageRef = useRef<string | null>(null);
  const memoryDebounceRef = useRef<NodeJS.Timeout | null>(null);

  // Initialize user ID
  useEffect(() => {
    userIdRef.current = getUserId();
  }, []);

  // Handle location changes - store in backend memory
  const handleLocationChange = useCallback(async (position: GeolocationPosition) => {
    console.log("Location changed:", position);
    setStoredLocation(position);
    
    if (userIdRef.current) {
      await storeLocationInMemory(position, userIdRef.current);
    }
  }, []);

  // Store a conversation turn (user question + agent response) as a memory
  const storeConversationTurn = useCallback(
    async (userMessage: string, agentResponse: string) => {
      if (!userIdRef.current) return;
      // Skip very short or trivial exchanges
      if (userMessage.length < 5 || agentResponse.length < 10) return;

      // Truncate to keep memory concise
      const truncate = (s: string, max: number) =>
        s.length > max ? s.slice(0, max) + "..." : s;

      const content = `User asked: "${truncate(userMessage, 200)}" — Agent replied: "${truncate(agentResponse, 300)}"`;

      try {
        const response = await fetch("/api/memories", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: userIdRef.current,
            content,
            memory_type: "general",
            metadata: {
              source: "conversation",
              timestamp: new Date().toISOString(),
            },
          }),
        });
        if (!response.ok) {
          console.error("Failed to store conversation memory:", await response.text());
        } else {
          console.log("Conversation turn stored as memory");
        }
      } catch (error) {
        console.error("Error storing conversation memory:", error);
      }
    },
    []
  );

  // Geolocation hook with change detection
  const {
    permissionState,
    requestLocation,
    isSupported: isGeolocationSupported,
  } = useGeolocation({
    enableHighAccuracy: true,
    timeout: 15000,
    maximumAge: 60000,
    significantChangeThreshold: 100, // 100 meters
    watch: true,
    onLocationChange: handleLocationChange,
  });

  // Check if we should show location permission modal on first visit
  useEffect(() => {
    const storedPermission = getStoredLocationPermission();
    
    // Only show modal if:
    // 1. Geolocation is supported
    // 2. We haven't asked before (no stored permission)
    // 3. Permission is not already granted
    if (
      isGeolocationSupported &&
      !storedPermission &&
      permissionState !== "granted" &&
      !locationRequested
    ) {
      // Small delay to let the page load first
      const timer = setTimeout(() => {
        setShowLocationModal(true);
      }, 1000);
      return () => clearTimeout(timer);
    }

    // If permission was previously granted, request location silently
    if (storedPermission === "granted" || permissionState === "granted") {
      requestLocation();
    }
  }, [isGeolocationSupported, permissionState, locationRequested, requestLocation]);

  // Handle location permission response
  const handleAllowLocation = useCallback(() => {
    setShowLocationModal(false);
    setLocationRequested(true);
    setStoredLocationPermission("granted");
    requestLocation();
  }, [requestLocation]);

  const handleDenyLocation = useCallback(() => {
    setShowLocationModal(false);
    setLocationRequested(true);
    setStoredLocationPermission("denied");
  }, []);
  const subtitleTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const [orderConfirmation, setOrderConfirmation] = useState<{
    item: string;
    platform: string;
    price: number;
  } | null>(null);
  const orderConfirmationTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const [agentActivity, setAgentActivity] = useState("");

  useEffect(() => {
    checkEnvironment().then(setEnvStatus);
  }, []);

  // Check if user has previously agreed to terms
  useEffect(() => {
    const agreedToTerms = localStorage.getItem("voiceCartTermsAgreed");
    if (agreedToTerms === "true") {
      setHasAgreedToTerms(true);
    }
  }, []);

  const conversation = useConversation({
    connectionType: "webrtc",
    clientTools: {
      redirect_to_checkout: async ({ url }: { url: string }) => {
        console.log("Redirecting to checkout:", url);
        window.open(url, "_blank", "noopener,noreferrer");
        return "Redirected to checkout successfully";
      },
      place_order: async ({
        item,
        platform,
        price,
      }: {
        item: string;
        platform: string;
        price: number;
      }) => {
        console.log(`Placing order: ${item} from ${platform} for $${price}`);
        // Show order confirmation overlay
        setOrderConfirmation({ item, platform, price });
        if (orderConfirmationTimeoutRef.current) {
          clearTimeout(orderConfirmationTimeoutRef.current);
        }
        orderConfirmationTimeoutRef.current = setTimeout(() => {
          setOrderConfirmation(null);
        }, 5000);
        return `Order placed: ${item} from ${platform} for $${price.toFixed(2)}. Payment processing via Visa.`;
      },
      open_cart: async () => {
        console.log("Opening cart");
        return "Cart opened successfully";
      },
      add_to_cart: async ({
        productId,
        quantity = 1,
      }: {
        productId: string;
        quantity?: number;
      }) => {
        console.log(`Adding to cart: ${productId} x${quantity}`);
        return `Added ${quantity} item(s) to cart`;
      },
    },
    onConnect: () => {
      console.log("Connected to conversation");
      setError(null);
      setViewState("listening");
    },
    onDisconnect: () => {
      console.log("Disconnected from conversation");
      setIsLoading(false);
      setViewState("initial");
      setMcpToolResult(null);
      setSubtitleText("");
      setAgentActivity("");
      setOrderConfirmation(null);
    },
    onError: (error) => {
      console.error("Conversation error:", error);
      if (isDemoMode) {
        setError(
          "Demo mode: This is a placeholder connection. Set up your AGENT_ID for real functionality."
        );
      } else {
        setError(`Conversation error: ${error.message || "Unknown error"}`);
      }
      setIsLoading(false);
    },
    onMCPToolCall: (toolCall) => {
      console.log("MCP tool call:", { toolCall });
      const uiResources = toolCall.result?.reduce((acc: any, result: any) => {
        if (result.type === "resource") {
          return [...acc, result.resource];
        }
        return acc;
      }, []);
      console.log("UI Resources:", uiResources);
      setMcpToolResult(uiResources);
      if (uiResources && uiResources.length > 0) {
        setViewState("results");
      }
    },
    onDebug: (debugInfo) => {
      console.log(
        "[v0] ElevenLabs onDebug callback triggered:",
        JSON.stringify(debugInfo, null, 2)
      );
    },
    onMessage: async (message) => {
      console.log("Message received:", message);
      const msg = (message as any);
      const source = msg?.source || msg?.role || "";
      const text = msg?.message || msg?.text || msg?.content || "";

      if (!text) return;

      if (source === "ai" || source === "agent") {
        // Agent speech — show as subtitle, overrides user transcription
        setSubtitleText(text);
        if (subtitleTimeoutRef.current) {
          clearTimeout(subtitleTimeoutRef.current);
        }
        subtitleTimeoutRef.current = setTimeout(() => {
          setSubtitleText("");
        }, 6000);

        // Detect agent activity for contextual status
        const lower = text.toLowerCase();
        if (lower.includes("search") || lower.includes("looking") || lower.includes("finding") || lower.includes("let me")) {
          setAgentActivity("Searching...");
        } else if (lower.includes("compar") || lower.includes("checking prices")) {
          setAgentActivity("Comparing prices...");
        } else if (lower.includes("order") && (lower.includes("plac") || lower.includes("confirm"))) {
          setAgentActivity("Placing order...");
        } else {
          setAgentActivity("");
        }

        // Store conversation turn as memory (debounced)
        if (pendingUserMessageRef.current) {
          const userMsg = pendingUserMessageRef.current;
          pendingUserMessageRef.current = null; // clear immediately to avoid duplicates

          // Debounce to avoid rapid-fire writes if agent sends multiple chunks
          if (memoryDebounceRef.current) {
            clearTimeout(memoryDebounceRef.current);
          }
          memoryDebounceRef.current = setTimeout(() => {
            storeConversationTurn(userMsg, text);
          }, 500);
        }
      } else if (source === "user") {
        // User speech transcription — show until agent speaks or timeout
        setSubtitleText(text);
        if (subtitleTimeoutRef.current) {
          clearTimeout(subtitleTimeoutRef.current);
        }
        subtitleTimeoutRef.current = setTimeout(() => {
          setSubtitleText("");
        }, 4000);

        // Store user message for pairing with agent response
        pendingUserMessageRef.current = text;

        // Fetch relevant memories based on user's query and inject as context
        if (userIdRef.current && text.length > 3) {
          try {
            const response = await fetch(
              `/api/memory-context?user_id=${encodeURIComponent(userIdRef.current)}&query=${encodeURIComponent(text)}`
            );
            if (response.ok) {
              const contextData = await response.json();
              if (contextData.context_summary) {
                console.log("Injecting memory context for query:", text);
                console.log("Context:", contextData.context_summary);
                // Send contextual update to the agent with relevant memories
                conversation.sendContextualUpdate(
                  `[User Context] ${contextData.context_summary}`
                );
              }
            }
          } catch (error) {
            console.error("Error fetching memory context:", error);
          }
        }
      }
    },
  });

  // DEV ONLY: keyboard shortcuts to test UI features
  // Press 1 = subtitle, 2 = order confirmation, 3 = cycle activity status
  useEffect(() => {
    if (process.env.NODE_ENV !== "development") return;
    const handler = (e: KeyboardEvent) => {
      // Don't trigger if typing in an input
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "1") {
        setViewState("listening"); // switch to listening so subtitle is visible
        setSubtitleText("I found Tonkotsu Ramen from Marufuku for $13.50 on DoorDash and $15.20 on Uber Eats.");
        if (subtitleTimeoutRef.current) clearTimeout(subtitleTimeoutRef.current);
        subtitleTimeoutRef.current = setTimeout(() => setSubtitleText(""), 6000);
      } else if (e.key === "0") {
        setViewState("initial"); // go back to landing page
        setSubtitleText("");
        setAgentActivity("");
      } else if (e.key === "2") {
        setOrderConfirmation({ item: "Tonkotsu Ramen — Marufuku Ramen", platform: "DoorDash", price: 13.5 });
        if (orderConfirmationTimeoutRef.current) clearTimeout(orderConfirmationTimeoutRef.current);
        orderConfirmationTimeoutRef.current = setTimeout(() => setOrderConfirmation(null), 5000);
      } else if (e.key === "3") {
        setAgentActivity((prev) =>
          prev === "" ? "Searching..." : prev === "Searching..." ? "Comparing prices..." : prev === "Comparing prices..." ? "Placing order..." : ""
        );
      } else if (e.key === "4") {
        // Mock product cards — matches VoiceCart minimal UI style
        const cardStyle = `margin:0;font-family:-apple-system,system-ui,'Segoe UI',sans-serif;background:#fff;color:#111;`;
        const mockCards = [
          {
            uri: "mock://card/1",
            mimeType: "text/html",
            text: `<html><body style="${cardStyle}">
              <div style="padding:24px 20px;">
                <div style="display:flex;justify-content:space-between;align-items:start;margin-bottom:16px;">
                  <div>
                    <div style="font-size:18px;font-weight:300;letter-spacing:-0.3px;color:#111;">Marufuku Ramen</div>
                    <div style="font-size:12px;color:#999;margin-top:3px;font-weight:300;">Japanese · 4.5★ · 0.8 mi</div>
                  </div>
                  <div style="font-size:10px;color:#999;border:1px solid #e5e5e5;border-radius:999px;padding:3px 10px;font-weight:400;white-space:nowrap;">DoorDash</div>
                </div>
                <div style="border-top:1px solid #f0f0f0;padding-top:14px;">
                  <div style="font-size:14px;font-weight:400;color:#333;margin-bottom:4px;">Tonkotsu Ramen</div>
                  <div style="font-size:12px;color:#999;font-weight:300;line-height:1.4;">Rich pork bone broth, chashu, soft-boiled egg, noodles</div>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:20px;">
                  <div style="display:flex;align-items:baseline;gap:6px;">
                    <span style="font-size:22px;font-weight:300;letter-spacing:-0.5px;">$13.50</span>
                    <span style="font-size:11px;color:#bbb;font-weight:300;">+ $2.99 delivery</span>
                  </div>
                  <div style="font-size:11px;color:#999;font-weight:300;">25 min</div>
                </div>
                <button style="width:100%;margin-top:20px;padding:11px;background:#111;color:#fff;border:none;border-radius:999px;font-size:13px;font-weight:400;cursor:pointer;letter-spacing:0.2px;">Order Now</button>
              </div>
            </body></html>`,
          },
          {
            uri: "mock://card/2",
            mimeType: "text/html",
            text: `<html><body style="${cardStyle}">
              <div style="padding:24px 20px;">
                <div style="display:flex;justify-content:space-between;align-items:start;margin-bottom:16px;">
                  <div>
                    <div style="font-size:18px;font-weight:300;letter-spacing:-0.3px;color:#111;">Oren's Hummus</div>
                    <div style="font-size:12px;color:#999;margin-top:3px;font-weight:300;">Mediterranean · 4.7★ · 1.2 mi</div>
                  </div>
                  <div style="font-size:10px;color:#999;border:1px solid #e5e5e5;border-radius:999px;padding:3px 10px;font-weight:400;white-space:nowrap;">Uber Eats</div>
                </div>
                <div style="border-top:1px solid #f0f0f0;padding-top:14px;">
                  <div style="font-size:14px;font-weight:400;color:#333;margin-bottom:4px;">Salmon Poke Bowl</div>
                  <div style="font-size:12px;color:#999;font-weight:300;line-height:1.4;">Fresh salmon, avocado, edamame, rice, ponzu sauce</div>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:20px;">
                  <div style="display:flex;align-items:baseline;gap:6px;">
                    <span style="font-size:22px;font-weight:300;letter-spacing:-0.5px;">$12.00</span>
                    <span style="font-size:11px;color:#bbb;font-weight:300;">+ $1.99 delivery</span>
                  </div>
                  <div style="font-size:11px;color:#999;font-weight:300;">30 min</div>
                </div>
                <button style="width:100%;margin-top:20px;padding:11px;background:#111;color:#fff;border:none;border-radius:999px;font-size:13px;font-weight:400;cursor:pointer;letter-spacing:0.2px;">Order Now</button>
              </div>
            </body></html>`,
          },
          {
            uri: "mock://card/3",
            mimeType: "text/html",
            text: `<html><body style="${cardStyle}">
              <div style="padding:24px 20px;">
                <div style="display:flex;justify-content:space-between;align-items:start;margin-bottom:16px;">
                  <div>
                    <div style="font-size:18px;font-weight:300;letter-spacing:-0.3px;color:#111;">Sunrise Deli</div>
                    <div style="font-size:12px;color:#999;margin-top:3px;font-weight:300;">Vietnamese · 4.3★ · 0.5 mi</div>
                  </div>
                  <div style="font-size:10px;color:#999;border:1px solid #e5e5e5;border-radius:999px;padding:3px 10px;font-weight:400;white-space:nowrap;">Instacart</div>
                </div>
                <div style="border-top:1px solid #f0f0f0;padding-top:14px;">
                  <div style="font-size:14px;font-weight:400;color:#333;margin-bottom:4px;">Banh Mi Sandwich</div>
                  <div style="font-size:12px;color:#999;font-weight:300;line-height:1.4;">Grilled pork, pickled daikon, jalape\u00f1o, cilantro, baguette</div>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:20px;">
                  <div style="display:flex;align-items:baseline;gap:6px;">
                    <span style="font-size:22px;font-weight:300;letter-spacing:-0.5px;">$9.50</span>
                    <span style="font-size:11px;color:#bbb;font-weight:300;">Free pickup</span>
                  </div>
                  <div style="font-size:11px;color:#999;font-weight:300;">15 min</div>
                </div>
                <button style="width:100%;margin-top:20px;padding:11px;background:#111;color:#fff;border:none;border-radius:999px;font-size:13px;font-weight:400;cursor:pointer;letter-spacing:0.2px;">Order Now</button>
              </div>
            </body></html>`,
          },
        ];
        setMcpToolResult(mockCards);
        setViewState("results");
        setSubtitleText("Here are 3 options near you. The Banh Mi from Sunrise is the cheapest at $9.50.");
        if (subtitleTimeoutRef.current) clearTimeout(subtitleTimeoutRef.current);
        subtitleTimeoutRef.current = setTimeout(() => setSubtitleText(""), 6000);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // Check for pending prompts when returning from detail page
  useEffect(() => {
    const pendingPrompt = sessionStorage.getItem("pendingPrompt");
    if (pendingPrompt && conversation.status === "connected") {
      conversation.sendUserMessage(pendingPrompt);
      sessionStorage.removeItem("pendingPrompt");
    }
  }, [conversation.status]);

  // Update volume level from audio frequency data
  useEffect(() => {
    if (conversation.status !== "connected") return;

    const updateVolume = () => {
      try {
        const frequencyData = conversation.getOutputByteFrequencyData();
        if (frequencyData && frequencyData.length > 0) {
          // Calculate average volume from frequency data
          const sum = frequencyData.reduce((a, b) => a + b, 0);
          const average = sum / frequencyData.length;
          // Normalize to 0-1 range (frequencyData values are 0-255)
          const normalized = average / 255;
          setVolumeLevel(normalized);
        }
      } catch (error) {
        // Silently handle if method not available
      }
    };

    const intervalId = setInterval(updateVolume, 50); // Update every 50ms

    return () => clearInterval(intervalId);
  }, [conversation.status]);

  async function startConversation() {
    // Check if user has agreed to terms first
    if (!hasAgreedToTerms) {
      setShowTermsModal(true);
      return;
    }

    try {
      setIsLoading(true);
      setError(null);

      const stream = await requestMicrophonePermission();
      if (!stream) {
        setError("Microphone permission is required for voice conversation");
        setIsLoading(false);
        return;
      }
      mediaStreamRef.current = stream;

      const { conversationToken, isDemo } = await getConversationToken();

      if (isDemo) {
        setIsDemoMode(true);
        setError(
          "Demo mode: Using placeholder agent ID. Set up your AGENT_ID environment variable for real functionality."
        );
        setIsLoading(false);
        return;
      }

      // Get user location for initial context
      const userId = userIdRef.current;
      let userLocation: string = "";
      
      // Get stored location for initial context
      const storedLocation = getStoredLocation();
      if (storedLocation) {
        // Fetch location memory if available
        try {
          const locationResponse = await fetch(`/api/location?user_id=${encodeURIComponent(userId)}`);
          if (locationResponse.ok) {
            const locationData = await locationResponse.json();
            userLocation = locationData.content || "";
          }
        } catch (e) {
          console.log("Could not fetch location memory");
        }
      }

      console.log("Starting conversation with user:", userId, "location:", userLocation);

      // Start session with location context (memory context is injected per-query)
      await conversation.startSession({
        conversationToken,
        dynamicVariables: {
          user_location: userLocation || "Location not available.",
          user_id: userId || "anonymous",
        },
      });
      
      setIsLoading(false);
    } catch (error) {
      console.error("Error starting conversation:", error);
      setError(
        error instanceof Error ? error.message : "Failed to start conversation"
      );
      setIsLoading(false);
    }
  }

  const handleAgreeToTerms = () => {
    setHasAgreedToTerms(true);
    localStorage.setItem("voiceCartTermsAgreed", "true");
    setShowTermsModal(false);
    // Now start the conversation
    startConversation();
  };

  const handleCancelTerms = () => {
    setShowTermsModal(false);
  };

  const stopConversation = useCallback(async () => {
    try {
      setIsLoading(true);
      await conversation.endSession();
      setError(null);
      setIsDemoMode(false);
      setViewState("initial");
      setMcpToolResult(null);
      setIsMuted(false);
      setSubtitleText("");
      setAgentActivity("");
      setOrderConfirmation(null);
    } catch (error) {
      console.error("Error stopping conversation:", error);
      setError(
        error instanceof Error ? error.message : "Failed to stop conversation"
      );
    } finally {
      setIsLoading(false);
    }
  }, [conversation]);

  const toggleMute = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getAudioTracks().forEach((track) => {
        track.enabled = !track.enabled;
      });
      setIsMuted((prev) => !prev);
    }
  }, []);

  const isConfigError =
    error?.includes("AGENT_ID") || error?.includes("ELEVENLABS_API_KEY");

  return (
    <div className="w-full h-screen flex flex-col bg-white">
      {/* Global Header - Always present but title opacity changes */}
      <header className="sticky top-0 z-50 bg-white">
        <nav className="w-full grid grid-cols-2 px-14 py-5">
          <div className="flex">
            <Link href="/" prefetch={true}>
              <VoiceCartLogo className="h-[20px] w-auto hover:text-gray-500" />
            </Link>
          </div>

          <div className="flex gap-4 justify-end">
            <Link
              href="https://github.com"
              target="_blank"
              rel="noopener noreferrer"
              className="py-0.5"
              aria-label="View source on GitHub"
            >
              <GithubLogo className="w-5 h-5 hover:text-gray-500 text-[#24292f]" />
            </Link>
          </div>
        </nav>
      </header>

      {/* Main Content */}
      <div className="flex-1 flex items-center justify-start overflow-auto">
        <AnimatePresence mode="wait">
          {/* Initial State */}
          {viewState === "initial" && (
            <motion.div
              key="initial"
              initial={{ opacity: 0, scale: 0.95, filter: "blur(10px)" }}
              animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0, scale: 0.95, filter: "blur(10px)" }}
              transition={{ duration: 0.3 }}
              className="w-full max-w-2xl mx-auto px-8"
            >
              <div className="flex flex-col items-center text-center space-y-8">
                {/* Title */}
                <h1 className="text-5xl font-light tracking-tight">
                  VoiceCart
                </h1>

                {/* Orb */}
                <div className="py-12">
                  <Orb size="large" />
                </div>

                {/* Description */}
                <p className="text-gray-600 max-w-md text-md">
                  Talk to buy anything. Your AI shopping agent finds the best
                  deal across every platform and pays for it — all by voice.
                </p>

                {/* Button */}
                <ConversationButton
                  onClick={startConversation}
                  disabled={conversation.status === "connected"}
                  isLoading={isLoading}
                  loadingText="Connecting..."
                >
                  Start Shopping
                </ConversationButton>

                {/* Powered by text */}
                <p className="text-gray-400 text-sm">
                  Powered by{" "}
                  <Link
                    href="https://elevenlabs.io/agents"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-gray-600 transition-colors underline"
                  >
                    ElevenLabs
                  </Link>
                  ,{" "}
                  <Link
                    href="https://anthropic.com"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-gray-600 transition-colors underline"
                  >
                    Claude
                  </Link>
                  , and{" "}
                  <Link
                    href="https://visa.com"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-gray-600 transition-colors underline"
                  >
                    Visa
                  </Link>
                </p>

                {/* Error Message */}
                {error && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, filter: "blur(5px)" }}
                    animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                    className={cn(
                      "text-sm p-4 rounded-lg max-w-md",
                      isDemoMode
                        ? "text-orange-600 bg-orange-50 border border-orange-200"
                        : "text-red-500 bg-red-50 border border-red-200"
                    )}
                  >
                    <div className="font-medium mb-2">
                      {isDemoMode ? "Demo Mode" : "Configuration Error"}
                    </div>
                    <div className="mb-3">{error}</div>
                    {(isConfigError || isDemoMode) && (
                      <div className="text-xs text-gray-600 space-y-2">
                        <div>To enable full functionality:</div>
                        <ol className="list-decimal list-inside space-y-1">
                          <li>Get your API key from ElevenLabs</li>
                          <li>
                            Create a conversational AI agent and copy the Agent
                            ID
                          </li>
                          <li>Set environment variables in your deployment</li>
                        </ol>
                      </div>
                    )}
                  </motion.div>
                )}
              </div>
            </motion.div>
          )}

          {/* Listening State */}
          {viewState === "listening" && !mcpToolResult && (
            <motion.div
              key="listening"
              initial={{ opacity: 0, scale: 0.95, filter: "blur(10px)" }}
              animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0, scale: 0.95, filter: "blur(10px)" }}
              transition={{ duration: 0.3 }}
              className="w-full max-w-2xl mx-auto px-8"
            >
              <div className="flex flex-col items-center text-center space-y-8">
                {/* Animated Orb */}
                <div className="py-12">
                  <Orb
                    size="large"
                    isAnimated={true}
                    isSpeaking={conversation.isSpeaking}
                    volumeLevel={volumeLevel}
                  />
                </div>

                {/* Status Text */}
                <motion.p
                  initial={{ opacity: 0, filter: "blur(8px)" }}
                  animate={{ opacity: 1, filter: "blur(0px)" }}
                  className="text-gray-400 text-4xl font-light tracking-tight"
                >
                  {isMuted ? "Muted" : agentActivity || (conversation.isSpeaking ? "Speaking..." : "Listening...")}
                </motion.p>

                {/* Subtitle — fixed height so no layout shift */}
                <div className="h-5 flex items-center justify-center">
                  <AnimatePresence>
                    {subtitleText && (
                      <motion.p
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.25 }}
                        className="text-gray-400 text-sm font-light max-w-md leading-relaxed text-center"
                      >
                        &ldquo;{subtitleText}&rdquo;
                      </motion.p>
                    )}
                  </AnimatePresence>
                </div>

                {/* Action Buttons */}
                <div className="flex items-center gap-3">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={toggleMute}
                    className={cn(
                      "rounded-full px-4 py-2 text-sm transition-colors",
                      isMuted && "bg-red-50 border-red-200 text-red-600 hover:bg-red-100"
                    )}
                  >
                    {isMuted ? "Unmute" : "Mute"}
                  </Button>
                  <ConversationButton
                    onClick={stopConversation}
                    isLoading={isLoading}
                    loadingText="Ending..."
                  >
                    End call
                  </ConversationButton>
                </div>
              </div>
            </motion.div>
          )}

          {/* Results State */}
          {viewState === "results" && mcpToolResult && (
            <motion.div
              key="results"
              initial={{ opacity: 0, filter: "blur(10px)" }}
              animate={{ opacity: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0, filter: "blur(10px)" }}
              transition={{ duration: 0.3 }}
              className="w-full mb-[5vh]"
            >
              <div className="w-full">
                {/* Compact header row with avatar, status, and end call button */}
                <div className="flex items-center justify-between px-14">
                  <div className="flex items-center gap-4">
                    {/* Small conversation orb */}
                    <Orb
                      size="small"
                      isAnimated={true}
                      isSpeaking={conversation.isSpeaking}
                      volumeLevel={volumeLevel}
                    />
                    <span className="text-gray-500 text-2xl font-light tracking-tight">
                      {isMuted ? "Muted" : agentActivity || (conversation.isSpeaking ? "Speaking..." : "Listening...")}
                    </span>
                  </div>

                  <div className="flex items-center gap-3">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={toggleMute}
                      className={cn(
                        "rounded-full px-4 py-2 text-sm transition-colors",
                        isMuted && "bg-red-50 border-red-200 text-red-600 hover:bg-red-100"
                      )}
                    >
                      {isMuted ? "Unmute" : "Mute"}
                    </Button>
                    <ConversationButton
                      onClick={stopConversation}
                      isLoading={isLoading}
                      loadingText="Ending..."
                    >
                      End call
                    </ConversationButton>
                  </div>
                </div>

                {/* Subtitle — fixed height so no layout shift */}
                <div className="h-8 flex items-center px-14">
                  <AnimatePresence>
                    {subtitleText && (
                      <motion.p
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.25 }}
                        className="text-gray-400 text-sm font-light leading-relaxed"
                      >
                        &ldquo;{subtitleText}&rdquo;
                      </motion.p>
                    )}
                  </AnimatePresence>
                </div>

                <div>
                  {/* Product Cards */}
                  <div className="flex gap-6 overflow-x-auto hide-scrollbar scroll-smooth pb-4 px-14">
                    {mcpToolResult.map((uiResource: any, index: number) => {
                      // If there's only 1 card, show it wider (likely a detail view)
                      const isSingleCard = mcpToolResult.length === 1;

                      const width = isSingleCard ? "100%" : 280;
                      const height = isSingleCard ? "75vh" : 400;

                      return (
                        <motion.div
                          key={index}
                          initial={{ opacity: 0, y: 20, filter: "blur(8px)" }}
                          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                          transition={{
                            duration: 0.5,
                            delay: index * 0.1,
                            ease: "easeOut",
                          }}
                          className="flex-shrink-0 transition-transform hover:scale-105"
                          style={{
                            width:
                              typeof width === "number" ? `${width}px` : width,
                            height:
                              typeof height === "number"
                                ? `${height}px`
                                : height,
                          }}
                        >
                          <div
                            ref={(el) => {
                              productRefs.current[index] = el;
                            }}
                            className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden h-full"
                          >
                            <UIResourceRenderer
                              resource={{
                                uri: uiResource.uri,
                                mimeType: uiResource.mimeType,
                                text: uiResource.text,
                              }}
                              onUIAction={async (result) => {
                                console.log("UI Action received:", result);

                                // Check if this is a detail/navigation action
                                if (
                                  result.type === "navigate" ||
                                  result.type === "detail" ||
                                  (result.type === "resource" &&
                                    result.payload?.resource)
                                ) {
                                  // Navigate to full-page detail view
                                  const resource =
                                    result.payload?.resource || result.payload;
                                  if (
                                    resource &&
                                    (resource.uri || resource.text)
                                  ) {
                                    const resourceParam = encodeURIComponent(
                                      JSON.stringify(resource)
                                    );
                                    router.push(
                                      `/product/${Date.now()}?resource=${resourceParam}`
                                    );
                                    return;
                                  }
                                }

                                // Handle other action types
                                switch (result.type) {
                                  case "prompt":
                                    conversation.sendUserMessage(
                                      result.payload.prompt
                                    );
                                    break;

                                  case "tool":
                                    if (
                                      result.payload.toolName ===
                                      "redirect_to_checkout"
                                    ) {
                                      const url = result.payload.params?.url;
                                      if (url) {
                                        window.open(
                                          url,
                                          "_blank",
                                          "noopener,noreferrer"
                                        );
                                      }
                                    } else if (
                                      result.payload.toolName === "place_order"
                                    ) {
                                      const prompt =
                                        result.payload.params?.prompt ||
                                        "Order this item for me";
                                      conversation.sendUserMessage(prompt);
                                    }
                                    break;

                                  case "link":
                                    // Check if this is a product detail link
                                    if (
                                      result.payload.url &&
                                      result.payload.url.includes("/products/")
                                    ) {
                                      // This might be a detail page - check if we have a resource
                                      if (result.payload.resource) {
                                        const resourceParam =
                                          encodeURIComponent(
                                            JSON.stringify(
                                              result.payload.resource
                                            )
                                          );
                                        router.push(
                                          `/product/${Date.now()}?resource=${resourceParam}`
                                        );
                                      } else {
                                        // Open external product page
                                        window.open(
                                          result.payload.url,
                                          "_blank",
                                          "noopener,noreferrer"
                                        );
                                      }
                                    } else if (result.payload.url) {
                                      window.open(
                                        result.payload.url,
                                        "_blank",
                                        "noopener,noreferrer"
                                      );
                                    }
                                    break;

                                  case "intent":
                                    if (
                                      result.payload.intent ===
                                        "view_details" ||
                                      result.payload.intent === "detail"
                                    ) {
                                      // Check if there's a detail resource in the payload
                                      if (result.payload.resource) {
                                        const resourceParam =
                                          encodeURIComponent(
                                            JSON.stringify(
                                              result.payload.resource
                                            )
                                          );
                                        router.push(
                                          `/product/${Date.now()}?resource=${resourceParam}`
                                        );
                                      } else {
                                        // Fall back to prompting for details
                                        const intentPrompt =
                                          result.payload.prompt ||
                                          `Show me details for this product`;
                                        conversation.sendUserMessage(
                                          intentPrompt
                                        );
                                      }
                                    } else {
                                      const intentPrompt =
                                        result.payload.prompt ||
                                        `Handle intent: ${result.payload.intent}`;
                                      conversation.sendUserMessage(
                                        intentPrompt
                                      );
                                    }
                                    break;

                                  default:
                                    console.log(
                                      "Unhandled UI action type:",
                                      result.type,
                                      result
                                    );
                                }
                              }}
                              htmlProps={{
                                autoResizeIframe: {
                                  width: false,
                                  height: true,
                                },
                              }}
                              iframeProps={{
                                style: { width: "100%", height: "100%" },
                              }}
                            />
                          </div>
                        </motion.div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Order Confirmation Overlay */}
      <AnimatePresence>
        {orderConfirmation && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
            onClick={() => setOrderConfirmation(null)}
          >
            <motion.div
              initial={{ scale: 0.8, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.8, opacity: 0 }}
              transition={{ duration: 0.4, ease: "easeOut" }}
              className="bg-white rounded-2xl shadow-2xl p-8 max-w-sm w-full mx-4 text-center"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Checkmark */}
              <motion.div
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                transition={{ delay: 0.2, type: "spring", stiffness: 200 }}
                className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4"
              >
                <svg className="w-8 h-8 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                  <motion.path
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ delay: 0.4, duration: 0.4 }}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M5 13l4 4L19 7"
                  />
                </svg>
              </motion.div>
              <h3 className="text-xl font-semibold text-gray-900 mb-1">Order Placed!</h3>
              <p className="text-gray-600 mb-4">
                {orderConfirmation.item}
              </p>
              <div className="flex items-center justify-center gap-3 text-sm text-gray-500">
                <span className="font-medium text-gray-900">${orderConfirmation.price.toFixed(2)}</span>
                <span>via {orderConfirmation.platform}</span>
              </div>
              <div className="mt-4 text-xs text-gray-400 flex items-center justify-center gap-1">
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                </svg>
                Paid with Visa
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Terms Modal */}
      <Dialog open={showTermsModal} onOpenChange={setShowTermsModal}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>VoiceCart Terms</DialogTitle>
          </DialogHeader>
          <div className="py-4">
            <p className="text-sm text-gray-600 space-y-2">
              By clicking &quot;Start Shopping&quot; and each time I interact with this AI
              agent, I consent to the recording, storage, and sharing of my
              communications with third-party service providers for the purpose
              of processing my orders. Voice data is processed by ElevenLabs.
              If you do not wish to have your conversations recorded, please
              refrain from using this service.
            </p>
          </div>
          <DialogFooter className="flex gap-2">
            <Button variant="outline" onClick={handleCancelTerms}>
              Cancel
            </Button>
            <Button onClick={handleAgreeToTerms}>Agree & Continue</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Location Permission Modal */}
      <Dialog open={showLocationModal} onOpenChange={setShowLocationModal}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <svg
                className="w-5 h-5 text-blue-500"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"
                />
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"
                />
              </svg>
              Enable Location
            </DialogTitle>
          </DialogHeader>
          <div className="py-4">
            <p className="text-sm text-gray-600 mb-3">
              VoiceCart uses your location to find nearby restaurants and stores,
              calculate accurate delivery times, and provide personalized recommendations.
            </p>
            <p className="text-xs text-gray-400">
              Your location is stored securely and only used to improve your shopping experience.
              You can disable this anytime in your browser settings.
            </p>
          </div>
          <DialogFooter className="flex gap-2">
            <Button variant="outline" onClick={handleDenyLocation}>
              Not Now
            </Button>
            <Button onClick={handleAllowLocation} className="bg-blue-500 hover:bg-blue-600">
              Allow Location
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
