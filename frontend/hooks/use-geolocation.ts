"use client";

import { useState, useEffect, useCallback, useRef } from "react";

export interface GeolocationPosition {
  latitude: number;
  longitude: number;
  accuracy: number;
  timestamp: number;
}

export interface GeolocationState {
  position: GeolocationPosition | null;
  error: GeolocationPositionError | null;
  loading: boolean;
  permissionState: PermissionState | null;
}

interface UseGeolocationOptions {
  enableHighAccuracy?: boolean;
  timeout?: number;
  maximumAge?: number;
  // Distance in meters to consider as a "significant" location change
  significantChangeThreshold?: number;
  // Whether to watch for continuous updates
  watch?: boolean;
  // Callback when location changes significantly
  onLocationChange?: (position: GeolocationPosition) => void;
}

const DEFAULT_OPTIONS: UseGeolocationOptions = {
  enableHighAccuracy: true,
  timeout: 10000,
  maximumAge: 60000, // 1 minute cache
  significantChangeThreshold: 100, // 100 meters
  watch: true,
};

// Calculate distance between two coordinates using Haversine formula
function calculateDistance(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): number {
  const R = 6371e3; // Earth's radius in meters
  const φ1 = (lat1 * Math.PI) / 180;
  const φ2 = (lat2 * Math.PI) / 180;
  const Δφ = ((lat2 - lat1) * Math.PI) / 180;
  const Δλ = ((lon2 - lon1) * Math.PI) / 180;

  const a =
    Math.sin(Δφ / 2) * Math.sin(Δφ / 2) +
    Math.cos(φ1) * Math.cos(φ2) * Math.sin(Δλ / 2) * Math.sin(Δλ / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));

  return R * c; // Distance in meters
}

export function useGeolocation(options: UseGeolocationOptions = {}) {
  const opts = { ...DEFAULT_OPTIONS, ...options };
  const optsRef = useRef(opts);
  optsRef.current = opts;

  const [state, setState] = useState<GeolocationState>({
    position: null,
    error: null,
    loading: false,
    permissionState: null,
  });

  const lastReportedPosition = useRef<GeolocationPosition | null>(null);
  const watchIdRef = useRef<number | null>(null);
  const permissionListenerRef = useRef<(() => void) | null>(null);

  // Check permission state
  const checkPermission = useCallback(async () => {
    if (!navigator.permissions) return null;
    
    try {
      const result = await navigator.permissions.query({ name: "geolocation" });
      setState((prev) => ({ ...prev, permissionState: result.state }));
      
      // Clean up previous listener if exists
      if (permissionListenerRef.current) {
        // Note: We can't remove the old listener without the old result reference
        // but we can prevent memory leaks by not adding duplicate listeners
      }
      
      // Listen for permission changes
      const handlePermissionChange = () => {
        setState((prev) => ({ ...prev, permissionState: result.state }));
      };
      result.addEventListener("change", handlePermissionChange);
      permissionListenerRef.current = () => {
        result.removeEventListener("change", handlePermissionChange);
      };
      
      return result.state;
    } catch {
      return null;
    }
  }, []);

  // Handle successful position
  const handleSuccess = useCallback(
    (position: globalThis.GeolocationPosition) => {
      const newPosition: GeolocationPosition = {
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
        timestamp: position.timestamp,
      };

      setState((prev) => ({
        ...prev,
        position: newPosition,
        error: null,
        loading: false,
      }));

      // Check if location changed significantly
      if (lastReportedPosition.current) {
        const distance = calculateDistance(
          lastReportedPosition.current.latitude,
          lastReportedPosition.current.longitude,
          newPosition.latitude,
          newPosition.longitude
        );

        if (distance >= (optsRef.current.significantChangeThreshold || 100)) {
          lastReportedPosition.current = newPosition;
          optsRef.current.onLocationChange?.(newPosition);
        }
      } else {
        // First position - always report
        lastReportedPosition.current = newPosition;
        optsRef.current.onLocationChange?.(newPosition);
      }
    },
    []
  );

  // Handle error
  const handleError = useCallback((error: GeolocationPositionError) => {
    setState((prev) => ({
      ...prev,
      error,
      loading: false,
    }));
  }, []);

  // Request location permission and get position
  const requestLocation = useCallback(async () => {
    if (!navigator.geolocation) {
      setState((prev) => ({
        ...prev,
        error: {
          code: 2,
          message: "Geolocation is not supported by this browser",
          PERMISSION_DENIED: 1,
          POSITION_UNAVAILABLE: 2,
          TIMEOUT: 3,
        } as GeolocationPositionError,
        loading: false,
      }));
      return;
    }

    setState((prev) => ({ ...prev, loading: true }));

    
    const geolocationOptions: PositionOptions = {
      enableHighAccuracy: optsRef.current.enableHighAccuracy,
      timeout: optsRef.current.timeout,
      maximumAge: optsRef.current.maximumAge,
    };

    // Get initial position
    navigator.geolocation.getCurrentPosition(
      handleSuccess,
      handleError,
      geolocationOptions
    );

    // Set up watch if enabled
    if (optsRef.current.watch && !watchIdRef.current) {
      watchIdRef.current = navigator.geolocation.watchPosition(
        handleSuccess,
        handleError,
        geolocationOptions
      );
    }
  }, [handleSuccess, handleError]);
 

  // Stop watching
  const stopWatching = useCallback(() => {
    if (watchIdRef.current !== null) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
  }, []);

  // Check permission on mount
  useEffect(() => {
    checkPermission();
  }, [checkPermission]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopWatching();
      // Clean up permission listener
      if (permissionListenerRef.current) {
        permissionListenerRef.current();
        permissionListenerRef.current = null;
      }
    };
  }, [stopWatching]);

  return {
    ...state,
    requestLocation,
    stopWatching,
    checkPermission,
    isSupported: typeof navigator !== "undefined" && "geolocation" in navigator,
  };
}

// Storage key for location permission state
const LOCATION_PERMISSION_KEY = "voiceCartLocationPermission";
const LOCATION_DATA_KEY = "voiceCartLastLocation";

export function getStoredLocationPermission(): "granted" | "denied" | "prompt" | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(LOCATION_PERMISSION_KEY) as "granted" | "denied" | "prompt" | null;
}

export function setStoredLocationPermission(state: "granted" | "denied" | "prompt") {
  if (typeof window === "undefined") return;
  localStorage.setItem(LOCATION_PERMISSION_KEY, state);
}

export function getStoredLocation(): GeolocationPosition | null {
  if (typeof window === "undefined") return null;
  const stored = localStorage.getItem(LOCATION_DATA_KEY);
  if (!stored) return null;
  try {
    return JSON.parse(stored);
  } catch {
    return null;
  }
}

export function setStoredLocation(position: GeolocationPosition) {
  if (typeof window === "undefined") return;
  localStorage.setItem(LOCATION_DATA_KEY, JSON.stringify(position));
}
