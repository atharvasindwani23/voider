import type React from "react";
import type { Metadata } from "next";
import "./globals.css";
import { BackgroundWave } from "@/components/background-wave";

export const metadata: Metadata = {
  title: "VoiceCart — Talk to Buy Anything",
  description:
    "Your AI shopping agent understands you, finds it, and pays for it. Voice-first agentic commerce across every platform.",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/Avatar.png", type: "image/png" },
    ],
    apple: "/apple-touch-icon.png",
  },
  openGraph: {
    title: "VoiceCart — Talk to Buy Anything",
    description:
      "Your AI shopping agent understands you, finds it, and pays for it. Voice-first agentic commerce across every platform.",
    images: [
      {
        url: "/eleven_shopping_og.png",
        width: 1200,
        height: 630,
        alt: "VoiceCart — Voice-First Agentic Commerce",
      },
    ],
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "VoiceCart — Talk to Buy Anything",
    description:
      "Your AI shopping agent understands you, finds it, and pays for it. Voice-first agentic commerce across every platform.",
    images: ["/eleven_shopping_og.png"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={"h-full w-full"}>
      <body className={`antialiased w-full h-full flex flex-col`}>
        <div className="flex flex-col flex-grow w-full">
          {children}
          <BackgroundWave />
        </div>
      </body>
    </html>
  );
}
