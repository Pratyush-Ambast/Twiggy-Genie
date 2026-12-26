import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy + Genie — AI Food Ordering & Remote MCP Ecosystem",
  description: "Order safely with Genie AI, verified dietary & allergen guardrails, live SSE tracking, group orders, and remote MCP tools.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans bg-surface text-zinc-900 min-h-screen antialiased">{children}</body>
    </html>
  );
}
