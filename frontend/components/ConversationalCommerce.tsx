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

  // Cleanup timeouts on unmount
  useEffect(() => {
    return () => {
      if (subtitleTimeoutRef.current) clearTimeout(subtitleTimeoutRef.current);
      if (orderConfirmationTimeoutRef.current) clearTimeout(orderConfirmationTimeoutRef.current);
      if (autoConfirmTimerRef.current) clearTimeout(autoConfirmTimerRef.current);
      if (memoryDebounceRef.current) clearTimeout(memoryDebounceRef.current);
      // Stop media stream tracks
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach(track => track.stop());
      }
    };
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

  // Orders from localStorage
  interface OrderRecord {
    id: string;
    title: string;
    price: string;
    vendor: string;
    image?: string;
    timestamp: number;
  }
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [showOrders, setShowOrders] = useState(false);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("voiceCartOrders");
      if (stored) setOrders(JSON.parse(stored));
    } catch (error) {
      console.error("Failed to load orders from localStorage:", error);
    }
  }, []);

  const saveOrder = useCallback((order: Omit<OrderRecord, "id" | "timestamp">) => {
    const newOrder: OrderRecord = {
      ...order,
      id: `order_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      timestamp: Date.now(),
    };
    setOrders((prev) => {
      const updated = [newOrder, ...prev];
      localStorage.setItem("voiceCartOrders", JSON.stringify(updated));
      return updated;
    });
  }, []);

  // Payment pipeline state
  type PaymentStep = "checkout" | "verifying" | "creating" | "processing" | "confirming" | "complete";
  const [checkoutState, setCheckoutState] = useState<{
    active: boolean;
    step: PaymentStep;
    product: { title: string; price: string; vendor: string; image?: string } | null;
    checkoutUrl?: string;
  }>({ active: false, step: "checkout", product: null });
  const autoConfirmTimerRef = useRef<NodeJS.Timeout | null>(null);

  const runPaymentProcessing = useCallback(async (product: { title: string; price: string; vendor: string; image?: string }) => {
    if (autoConfirmTimerRef.current) { clearTimeout(autoConfirmTimerRef.current); autoConfirmTimerRef.current = null; }
    const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
    const jitter = (base: number) => base + Math.floor(Math.random() * base * 0.6);

    setCheckoutState((prev) => ({ ...prev, step: "verifying" }));
    await wait(jitter(600));
    setCheckoutState((prev) => ({ ...prev, step: "creating" }));
    await wait(jitter(1400));
    setCheckoutState((prev) => ({ ...prev, step: "processing" }));
    await wait(jitter(2200));
    setCheckoutState((prev) => ({ ...prev, step: "confirming" }));
    await wait(jitter(800));
    setCheckoutState((prev) => ({ ...prev, step: "complete" }));

    saveOrder({ title: product.title, price: product.price, vendor: product.vendor, image: product.image });

    setTimeout(() => {
      setCheckoutState({ active: false, step: "checkout", product: null });
    }, 4000);
  }, [saveOrder]);

  // Try to find a product image from current MCP results
  const findProductImage = useCallback((title: string) => {
    if (!mcpToolResult) return undefined;
    const titleLower = title.toLowerCase();
    for (const r of mcpToolResult) {
      if (r._isTextFallback) {
        // Global catalog JSON cards
        try {
          const p = JSON.parse(r.text);
          if (p.title && titleLower.includes(p.title.toLowerCase().slice(0, 10))) {
            return p.media?.[0]?.url || p.featuredImage?.url || p.image?.src || p.images?.[0]?.src || undefined;
          }
        } catch { /* */ }
      } else if (r.text && typeof r.text === "string") {
        // Allbirds MCP-UI HTML resources — extract img src from HTML
        const html = r.text;
        // Check if this resource's title roughly matches
        const titleMatch = html.match(/<(?:h[1-6]|span|p|div)[^>]*class="[^"]*title[^"]*"[^>]*>([^<]+)</i);
        const altMatch = html.match(/alt=["']([^"']+)["']/i);
        const resourceTitle = titleMatch?.[1] || altMatch?.[1] || "";
        if (resourceTitle && titleLower.includes(resourceTitle.toLowerCase().slice(0, 10))) {
          const imgMatch = html.match(/src=["'](https?:\/\/[^"']+\.(?:jpg|jpeg|png|webp|gif)[^"']*)["']/i);
          if (imgMatch?.[1]) return imgMatch[1];
        }
        // Fallback: if no title match, try matching any resource that has an img
        if (!resourceTitle) {
          const imgMatch = html.match(/src=["'](https?:\/\/[^"']+\.(?:jpg|jpeg|png|webp|gif)[^"']*)["']/i);
          if (imgMatch?.[1]) return imgMatch[1];
        }
      }
    }
    return undefined;
  }, [mcpToolResult]);

  const runPaymentPipeline = useCallback((
    product: { title: string; price: string; vendor: string; image?: string },
    opts?: { checkoutUrl?: string; skipCheckout?: boolean; autoConfirm?: boolean }
  ) => {
    // Try to find image from displayed products if not provided
    const image = product.image || findProductImage(product.title);
    const productWithImage = { ...product, image: image || product.image };

    if (opts?.skipCheckout) {
      setCheckoutState({ active: true, step: "verifying", product: productWithImage });
      runPaymentProcessing(productWithImage);
    } else {
      setCheckoutState({ active: true, step: "checkout", product: productWithImage, checkoutUrl: opts?.checkoutUrl });
      // Auto-confirm after brief delay when triggered by agent
      if (opts?.autoConfirm) {
        autoConfirmTimerRef.current = setTimeout(() => {
          runPaymentProcessing(productWithImage);
        }, 1800);
      }
    }
  }, [runPaymentProcessing, findProductImage]);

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
      redirect_to_checkout: async ({ url, title, price, vendor }: { url: string; title?: string; price?: string; vendor?: string }) => {
        console.log("Initiating checkout:", url);
        runPaymentPipeline(
          { title: title || "Item", price: price || "", vendor: vendor || "Allbirds" },
          { checkoutUrl: url, autoConfirm: true }
        );
        return "Checkout opened and payment is being processed.";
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
        console.log(`Processing payment: ${item} from ${platform} — $${price}`);
        runPaymentPipeline(
          { title: item, price: price.toFixed(2), vendor: platform },
          { skipCheckout: true }
        );
        return `Order is being processed for ${item} from ${platform}.`;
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
      const tc = toolCall as any;
      const toolName = tc.tool_name || tc.name || "unknown";
      const state = tc.state || "unknown";
      console.log(`🔧 MCP [${state}] ${toolName}`, tc.parameters || {});

      // Handle different states of the tool call lifecycle
      if (state === "loading") {
        setAgentActivity(`Searching: ${toolName}...`);
        return; // Wait for success/failure
      }

      if (state === "failure") {
        console.error(`❌ ${toolName} failed:`, tc.error_message);
        setAgentActivity("");
        return;
      }

      if (state === "awaiting_approval") {
        console.log(`⏳ ${toolName} awaiting approval`);
        return;
      }

      // state === "success" — process results
      const results = tc.result;
      if (!results || !Array.isArray(results)) {
        console.log(`⚠️ ${toolName}: success but no result array`, typeof results);
        setAgentActivity("");
        return;
      }

      console.log(`🔧 ${toolName} result: ${results.length} entries, types: [${results.map((r: any) => r.type).join(", ")}]`);

      // 1. Check for UI resources (Allbirds/Storefront MCP returns these)
      const uiResources = results.reduce((acc: any, r: any) => {
        if (r.type === "resource") return [...acc, r.resource];
        return acc;
      }, []);

      if (uiResources.length > 0) {
        console.log(`✅ ${toolName} returned ${uiResources.length} UI resources`);
        setMcpToolResult(uiResources);
        setViewState("results");
        setAgentActivity("");
        return;
      }

      // 2. Fallback: parse text results for product data
      const textResults = results.filter((r: any) => r.type === "text");
      if (textResults.length > 0) {
        for (const tr of textResults) {
          try {
            const parsed = JSON.parse(tr.text);
            // Handle both array responses (Bright Data) and object responses (Shopify)
            const products = Array.isArray(parsed)
              ? parsed
              : (parsed.products || parsed.offers || parsed.results || parsed.organic || []);
            if (products.length > 0) {
              console.log(`✅ Parsed ${products.length} products from text (${toolName})`);
              const syntheticResources = products.slice(0, 6).map((p: any) => ({
                uri: `ui://product/${p.product_id || p.id || p.asin || p.title || "item"}`,
                mimeType: "application/json",
                text: JSON.stringify({ ...p, _source_tool: toolName }),
                _isTextFallback: true,
              }));
              setMcpToolResult(syntheticResources);
              setViewState("results");
              setAgentActivity("");
              return;
            }
          } catch {
            console.log(`📝 ${toolName} non-JSON text:`, tr.text?.substring(0, 200));
          }
        }
      }

      console.log(`⚠️ ${toolName}: no displayable results found`);
      setAgentActivity("");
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
      } else if (e.key === "5") {
        runPaymentPipeline(
          { title: "Tree Dasher 2", price: "120.00", vendor: "Allbirds" },
          { checkoutUrl: "https://allbirds.com/cart/123:1" }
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

          <div className="flex gap-4 justify-end items-center">
            <button
              onClick={() => setShowOrders(true)}
              className="relative py-0.5 text-gray-600 hover:text-gray-900 transition-colors"
              aria-label="View orders"
            >
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 10.5V6a3.75 3.75 0 10-7.5 0v4.5m11.356-1.993l1.263 12c.07.665-.45 1.243-1.119 1.243H4.25a1.125 1.125 0 01-1.12-1.243l1.264-12A1.125 1.125 0 015.513 7.5h12.974c.576 0 1.059.435 1.119 1.007zM8.625 10.5a.375.375 0 11-.75 0 .375.375 0 01.75 0zm7.5 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" />
              </svg>
              {orders.length > 0 && (
                <span className="absolute -top-1 -right-1.5 w-4 h-4 bg-black text-white text-[9px] font-medium rounded-full flex items-center justify-center">
                  {orders.length}
                </span>
              )}
            </button>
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
                  Voider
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

                {/* Subtitle — single line with ellipsis */}
                <div className="h-5 flex items-center justify-center px-8">
                  <AnimatePresence>
                    {subtitleText && (
                      <motion.p
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.25 }}
                        className="text-gray-400 text-sm font-light max-w-md text-center truncate"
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

                {/* Subtitle — single line with ellipsis truncation */}
                <div className="h-8 flex items-center px-14">
                  <AnimatePresence>
                    {subtitleText && (
                      <motion.p
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.25 }}
                        className="text-gray-400 text-sm font-light truncate w-full"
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
                      const isSingleCard = mcpToolResult.length === 1;
                      const width = isSingleCard ? "100%" : 280;
                      const height = isSingleCard ? "75vh" : 400;

                      // Text fallback card (Shopify global or Bright Data results)
                      if (uiResource._isTextFallback) {
                        let product: any = {};
                        try { product = JSON.parse(uiResource.text); } catch { /* */ }
                        const title = product.title || product.name || "Product";
                        // Price: Shopify nested format OR Bright Data direct price
                        const rawPrice = product.priceRange?.min?.amount || product.priceRange?.minVariantPrice?.amount
                          || product.price_range?.min || product.price || product.final_price || "";
                        const priceNum = typeof rawPrice === "number" ? rawPrice : parseFloat(String(rawPrice).replace(/[^0-9.]/g, ""));
                        const price = !isNaN(priceNum) && priceNum > 0 ? (priceNum >= 100 ? (priceNum / 100).toFixed(2) : priceNum.toFixed(2)) : rawPrice;
                        const currency = product.priceRange?.min?.currency || product.priceRange?.minVariantPrice?.currencyCode
                          || product.price_range?.currency || product.currency || "USD";
                        const description = product.description || product.uniqueSellingPoint || product.snippet || "";
                        // URL: Shopify format OR Bright Data direct url/link
                        const url = product.lookupUrl || product.variants?.[0]?.variantUrl || product.url
                          || product.link || product.onlineStoreUrl || product.product_url || "#";
                        // Image: Shopify format OR Bright Data direct image/thumbnail
                        const image = product.media?.[0]?.url || product.featuredImage?.url || product.image?.src
                          || product.images?.[0]?.src || (typeof product.image === "string" ? product.image : null)
                          || product.thumbnail || null;
                        // Vendor: Shopify format OR Bright Data brand/source
                        const sourceTool = product._source_tool || "";
                        const vendor = product.variants?.[0]?.shop?.name || product.vendor || product.brand
                          || product.shop_name || product.source || product.seller_name
                          || (sourceTool.includes("amazon") ? "Amazon" : "")
                          || "";

                        return (
                          <motion.div
                            key={index}
                            initial={{ opacity: 0, y: 20, filter: "blur(8px)" }}
                            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                            transition={{ duration: 0.5, delay: index * 0.1, ease: "easeOut" }}
                            className="flex-shrink-0 transition-transform hover:scale-105"
                            style={{ width: typeof width === "number" ? `${width}px` : width, minHeight: "200px" }}
                          >
                            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden h-full flex flex-col">
                              {image && (
                                <div className="w-full h-40 bg-gray-50 overflow-hidden">
                                  <img src={image} alt={title} className="w-full h-full object-cover" />
                                </div>
                              )}
                              <div className="p-4 flex flex-col flex-1">
                                <div className="flex items-center justify-between mb-1">
                                  {vendor && <p className="text-xs text-gray-400">{vendor}</p>}
                                  {product.rating && <p className="text-xs text-gray-400">{product.rating}★</p>}
                                </div>
                                <h3 className="font-medium text-sm text-gray-900 line-clamp-2 mb-1">{title}</h3>
                                {description && <p className="text-xs text-gray-500 line-clamp-2 mb-2">{description}</p>}
                                <div className="mt-auto flex items-center justify-between">
                                  {price && <span className="text-lg font-semibold text-gray-900">{currency === "USD" ? "$" : currency}{price}</span>}
                                  <button
                                    onClick={() => {
                                      if (url !== "#") {
                                        runPaymentPipeline(
                                          { title, price: typeof price === "string" ? price : String(price), vendor: vendor || "Store", image: image || undefined },
                                          { checkoutUrl: url }
                                        );
                                      } else {
                                        conversation.sendUserMessage(`Tell me more about ${title}`);
                                      }
                                    }}
                                    className="text-xs bg-black text-white px-4 py-1.5 rounded-full hover:bg-gray-800 transition-colors"
                                  >
                                    {url !== "#" ? "Buy Now" : "Details"}
                                  </button>
                                </div>
                              </div>
                            </div>
                          </motion.div>
                        );
                      }

                      // MCP UI resource card (from Allbirds / Shopify Storefront MCP)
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
                                        runPaymentPipeline(
                                          { title: result.payload.params?.title || "Item", price: result.payload.params?.price || "", vendor: result.payload.params?.vendor || "Store" },
                                          { checkoutUrl: url, autoConfirm: true }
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
                                    if (
                                      result.payload.url &&
                                      result.payload.url.includes("/products/")
                                    ) {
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

      {/* Payment Pipeline Modal */}
      <AnimatePresence>
        {checkoutState.active && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
          >
            <motion.div
              initial={{ scale: 0.9, opacity: 0, y: 20 }}
              animate={{ scale: 1, opacity: 1, y: 0 }}
              exit={{ scale: 0.9, opacity: 0, y: 20 }}
              transition={{ duration: 0.4, ease: "easeOut" }}
              className="bg-white rounded-3xl shadow-2xl max-w-sm w-full mx-4 overflow-hidden"
            >
              <AnimatePresence mode="wait">
                {/* Phase 1: Checkout Summary */}
                {checkoutState.step === "checkout" && checkoutState.product && (
                  <motion.div
                    key="checkout-form"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0, x: -30 }}
                    transition={{ duration: 0.3 }}
                    className="p-6"
                  >
                    <div className="flex items-center justify-between mb-5">
                      <h3 className="text-sm font-medium text-gray-900 uppercase tracking-wider">Checkout</h3>
                      <button onClick={() => { if (autoConfirmTimerRef.current) clearTimeout(autoConfirmTimerRef.current); setCheckoutState({ active: false, step: "checkout", product: null }); }} className="text-gray-400 hover:text-gray-600">
                        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" /></svg>
                      </button>
                    </div>

                    {/* Product */}
                    <div className="flex items-start gap-4 mb-5 pb-5 border-b border-gray-100">
                      {checkoutState.product.image ? (
                        <img src={checkoutState.product.image} alt="" className="w-16 h-16 rounded-xl object-cover bg-gray-100" />
                      ) : (
                        <div className="w-16 h-16 rounded-xl bg-gray-100 flex items-center justify-center">
                          <svg className="w-6 h-6 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}><path strokeLinecap="round" strokeLinejoin="round" d="M15.75 10.5V6a3.75 3.75 0 10-7.5 0v4.5m11.356-1.993l1.263 12c.07.665-.45 1.243-1.119 1.243H4.25a1.125 1.125 0 01-1.12-1.243l1.264-12A1.125 1.125 0 015.513 7.5h12.974c.576 0 1.059.435 1.119 1.007zM8.625 10.5a.375.375 0 11-.75 0 .375.375 0 01.75 0zm7.5 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" /></svg>
                        </div>
                      )}
                      <div className="flex-1 min-w-0">
                        <p className="text-xs text-gray-400">{checkoutState.product.vendor}</p>
                        <p className="font-medium text-gray-900 text-sm">{checkoutState.product.title}</p>
                        <p className="text-lg font-semibold text-gray-900 mt-0.5">${checkoutState.product.price}</p>
                      </div>
                    </div>

                    {/* Shipping */}
                    <div className="mb-4">
                      <div className="flex items-center gap-2 mb-2">
                        <svg className="w-3.5 h-3.5 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M15 10.5a3 3 0 11-6 0 3 3 0 016 0z" /><path strokeLinecap="round" strokeLinejoin="round" d="M19.5 10.5c0 7.142-7.5 11.25-7.5 11.25S4.5 17.642 4.5 10.5a7.5 7.5 0 1115 0z" /></svg>
                        <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Ship to</span>
                      </div>
                      <p className="text-sm text-gray-700 pl-5.5 ml-0.5">450 Serra Mall, Stanford, CA 94305</p>
                    </div>

                    {/* Payment Method */}
                    <div className="mb-6">
                      <div className="flex items-center gap-2 mb-2">
                        <svg className="w-3.5 h-3.5 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M2.25 8.25h19.5M2.25 9h19.5m-16.5 5.25h6m-6 2.25h3m-3.75 3h15a2.25 2.25 0 002.25-2.25V6.75A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25v10.5A2.25 2.25 0 004.5 19.5z" /></svg>
                        <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Payment</span>
                      </div>
                      <div className="flex items-center gap-2 pl-5.5 ml-0.5">
                        <div className="bg-[#5A31F4] text-white text-[9px] font-bold px-1.5 py-0.5 rounded">SHOP</div>
                        <span className="text-sm text-gray-700">Shop Pay</span>
                      </div>
                    </div>

                    {/* Total */}
                    <div className="flex justify-between items-center py-3 border-t border-gray-100 mb-5">
                      <span className="text-sm text-gray-500">Total</span>
                      <span className="text-xl font-semibold text-gray-900">${checkoutState.product.price}</span>
                    </div>

                    {/* Pay Button */}
                    <button
                      onClick={() => runPaymentProcessing(checkoutState.product!)}
                      className="w-full bg-[#5A31F4] hover:bg-[#4925d1] text-white font-medium py-3.5 rounded-2xl transition-colors flex items-center justify-center gap-2"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" /></svg>
                      Pay with Shop Pay
                    </button>

                    <div className="flex items-center justify-center gap-1.5 mt-3">
                      <svg className="w-3 h-3 text-green-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}><path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" /></svg>
                      <span className="text-[10px] text-gray-400">Secured by Shopify Checkout</span>
                    </div>
                  </motion.div>
                )}

                {/* Phase 2: Processing Steps */}
                {checkoutState.step !== "checkout" && checkoutState.step !== "complete" && checkoutState.product && (
                  <motion.div
                    key="processing"
                    initial={{ opacity: 0, x: 30 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.3 }}
                    className="p-8"
                  >
                    <div className="text-center mb-6">
                      <p className="text-xs text-gray-400 uppercase tracking-wider mb-1">{checkoutState.product.vendor}</p>
                      <h3 className="text-lg font-medium text-gray-900">{checkoutState.product.title}</h3>
                      {checkoutState.product.price && <p className="text-2xl font-light text-gray-900 mt-1">${checkoutState.product.price}</p>}
                    </div>

                    <div className="space-y-3">
                      {[
                        { key: "verifying", label: "Verifying item availability" },
                        { key: "creating", label: "Creating secure checkout" },
                        { key: "processing", label: "Processing via Shop Pay" },
                        { key: "confirming", label: "Confirming with merchant" },
                      ].map((s, idx) => {
                        const stepOrder = ["verifying", "creating", "processing", "confirming", "complete"];
                        const currentIdx = stepOrder.indexOf(checkoutState.step);
                        const thisIdx = stepOrder.indexOf(s.key);
                        const isActive = thisIdx === currentIdx;
                        const isDone = thisIdx < currentIdx;
                        const isPending = thisIdx > currentIdx;

                        return (
                          <motion.div
                            key={s.key}
                            initial={{ opacity: 0, x: -10 }}
                            animate={{ opacity: 1, x: 0 }}
                            transition={{ delay: idx * 0.1 }}
                            className={cn(
                              "flex items-center gap-3 py-2 px-3 rounded-xl transition-all duration-300",
                              isActive && "bg-gray-50",
                              isDone && "opacity-60"
                            )}
                          >
                            <div className={cn(
                              "w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0 transition-all duration-500",
                              isDone && "bg-green-500",
                              isActive && "bg-black",
                              isPending && "bg-gray-200"
                            )}>
                              {isDone ? (
                                <svg className="w-3.5 h-3.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                                </svg>
                              ) : isActive ? (
                                <motion.div
                                  animate={{ rotate: 360 }}
                                  transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                                  className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full"
                                />
                              ) : (
                                <div className="w-2 h-2 bg-gray-400 rounded-full" />
                              )}
                            </div>
                            <span className={cn(
                              "text-sm transition-colors duration-300",
                              isActive && "text-gray-900 font-medium",
                              isDone && "text-gray-500",
                              isPending && "text-gray-400"
                            )}>
                              {s.label}
                            </span>
                          </motion.div>
                        );
                      })}
                    </div>

                    <div className="flex items-center justify-center gap-1.5 mt-6 pt-4 border-t border-gray-100">
                      <div className="bg-[#5A31F4] text-white text-[8px] font-bold px-1.5 py-0.5 rounded">SHOP</div>
                      <span className="text-[10px] text-gray-400">Secured by Shop Pay</span>
                    </div>
                  </motion.div>
                )}

                {/* Phase 3: Complete */}
                {checkoutState.step === "complete" && checkoutState.product && (
                  <motion.div
                    key="complete"
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.4 }}
                    className="p-8"
                  >
                    <div className="text-center">
                      <motion.div
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ type: "spring", damping: 10, stiffness: 200 }}
                        className="w-16 h-16 bg-green-500 rounded-full flex items-center justify-center mx-auto mb-4"
                      >
                        <svg className="w-8 h-8 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                          <motion.path initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 0.2, duration: 0.4 }} strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                        </svg>
                      </motion.div>
                      <p className="text-lg font-medium text-gray-900">Order Confirmed</p>
                      <p className="text-sm text-gray-500 mt-1">{checkoutState.product.title}</p>
                      <p className="text-xl font-semibold text-gray-900 mt-2">${checkoutState.product.price}</p>
                      <div className="mt-4 flex items-center justify-center gap-2 text-xs text-gray-400">
                        <div className="bg-[#5A31F4] text-white text-[8px] font-bold px-1.5 py-0.5 rounded">SHOP</div>
                        <span>Paid with Shop Pay</span>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Orders Panel */}
      <AnimatePresence>
        {showOrders && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-sm"
            onClick={() => setShowOrders(false)}
          >
            <motion.div
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", damping: 25, stiffness: 300 }}
              className="bg-white w-full max-w-sm h-full shadow-2xl overflow-y-auto"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="p-6">
                <div className="flex items-center justify-between mb-6">
                  <h2 className="text-lg font-medium text-gray-900">Orders</h2>
                  <button onClick={() => setShowOrders(false)} className="text-gray-400 hover:text-gray-600">
                    <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" /></svg>
                  </button>
                </div>

                {orders.length === 0 ? (
                  <div className="text-center py-16">
                    <svg className="w-12 h-12 text-gray-200 mx-auto mb-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 10.5V6a3.75 3.75 0 10-7.5 0v4.5m11.356-1.993l1.263 12c.07.665-.45 1.243-1.119 1.243H4.25a1.125 1.125 0 01-1.12-1.243l1.264-12A1.125 1.125 0 015.513 7.5h12.974c.576 0 1.059.435 1.119 1.007zM8.625 10.5a.375.375 0 11-.75 0 .375.375 0 01.75 0zm7.5 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" />
                    </svg>
                    <p className="text-gray-400 text-sm">No orders yet</p>
                    <p className="text-gray-300 text-xs mt-1">Your purchases will appear here</p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {orders.map((order) => (
                      <motion.div
                        key={order.id}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="flex items-start gap-3 p-3 rounded-xl bg-gray-50 border border-gray-100"
                      >
                        {order.image ? (
                          <img src={order.image} alt="" className="w-12 h-12 rounded-lg object-cover bg-gray-200" />
                        ) : (
                          <div className="w-12 h-12 rounded-lg bg-gray-200 flex items-center justify-center flex-shrink-0">
                            <svg className="w-5 h-5 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 10.5V6a3.75 3.75 0 10-7.5 0v4.5m11.356-1.993l1.263 12c.07.665-.45 1.243-1.119 1.243H4.25a1.125 1.125 0 01-1.12-1.243l1.264-12A1.125 1.125 0 015.513 7.5h12.974c.576 0 1.059.435 1.119 1.007zM8.625 10.5a.375.375 0 11-.75 0 .375.375 0 01.75 0zm7.5 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" />
                            </svg>
                          </div>
                        )}
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-gray-900 truncate">{order.title}</p>
                          <p className="text-xs text-gray-400">{order.vendor}</p>
                          <div className="flex items-center justify-between mt-1.5">
                            <span className="text-sm font-semibold text-gray-900">${order.price}</span>
                            <span className="text-[10px] text-gray-400">
                              {new Date(order.timestamp).toLocaleDateString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}
                            </span>
                          </div>
                        </div>
                        <div className="flex items-center gap-1 mt-0.5">
                          <svg className="w-3 h-3 text-green-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}><path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" /></svg>
                        </div>
                      </motion.div>
                    ))}
                  </div>
                )}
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
              Voider uses your location to find nearby restaurants and stores,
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
