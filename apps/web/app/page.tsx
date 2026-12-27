"use client";

import { Compass, ExternalLink, Package, RefreshCw, ShoppingBag, Sparkles, User, Users, UtensilsCrossed } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { API_URL, apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import { CartState, Order, UserState } from "@/lib/types";
import { CartDrawer } from "@/components/CartDrawer";
import { DiscoverView } from "@/components/DiscoverView";
import { GenieChatView } from "@/components/GenieChatView";
import { GroupsView } from "@/components/GroupsView";
import { OrdersView } from "@/components/OrdersView";
import { ProfileView } from "@/components/ProfileView";

type Tab = "genie" | "discover" | "orders" | "groups" | "profile";

export default function HomePage() {
  const [tab, setTab] = useState<Tab>("genie");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserState | null>(null);
  const [cart, setCart] = useState<CartState | null>(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [weather, setWeather] = useState<any>(null);
  const [timeLabel, setTimeLabel] = useState("Ready to order");
  const [trackOrderId, setTrackOrderId] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);
  const [bootStatus, setBootStatus] = useState("Connecting to Twiggy Commerce API & MCP Server…");
  const [bootError, setBootError] = useState<string | null>(null);

  const hydrateSession = async (tok: string) => {
    const profile = await apiFetch<UserState>("/api/profile", {}, tok);
    setUser(profile);
    const cartData = await apiFetch<CartState>("/api/cart", {}, tok);
    setCart(cartData);
    apiFetch<any>(`/api/recommendations?city=${encodeURIComponent(profile.profile.city)}&limit=4`, {}, tok)
      .then((rec) => {
        setWeather(rec.weather);
        if (rec.time_context?.label) setTimeLabel(rec.time_context.label);
      })
      .catch(() => {});
  };

  const bootstrapSession = useCallback(async () => {
    setBooting(true);
    setBootError(null);
    const maxAttempts = 4;
    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        setBootStatus(
          attempt === 1
            ? "Connecting to Twiggy Commerce API & MCP Server…"
            : `Waking up Twiggy backend… (attempt ${attempt}/${maxAttempts})`
        );
        let tok = getStoredToken();
        if (tok) {
          try {
            await hydrateSession(tok);
            setToken(tok);
            setBooting(false);
            return;
          } catch (innerErr: any) {
            // Clear only auth failures; rethrow network/cold-start errors to retry cleanly
            const msg = String(innerErr?.message || "");
            if (msg.includes("401") || msg.toLowerCase().includes("token") || msg.toLowerCase().includes("unauthorized")) {
              setStoredToken(null);
              tok = null;
            } else {
              throw innerErr;
            }
          }
        }
        const evalRes = await apiFetch<{ token: string }>(
          "/api/eval/token",
          {
            method: "POST",
            body: JSON.stringify({ diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500 }),
          },
          null
        );
        setStoredToken(evalRes.token);
        setToken(evalRes.token);
        await hydrateSession(evalRes.token);
        setBooting(false);
        return;
      } catch (err: any) {
        if (attempt < maxAttempts) {
          await new Promise((r) => setTimeout(r, 2000 * attempt));
        } else {
          setBootError(err?.message || "Backend is waking up or unreachable.");
          setBooting(false);
        }
      }
    }
  }, []);

  useEffect(() => {
    bootstrapSession();
  }, [bootstrapSession]);

  const handleAuth = async (newToken: string, newUser?: UserState) => {
    setStoredToken(newToken);
    setToken(newToken);
    if (newUser) setUser(newUser);
    await hydrateSession(newToken);
  };

  const handleLogout = () => {
    setStoredToken(null);
    setToken(null);
    setUser(null);
    setCart(null);
    setTab("profile");
  };

  const addDishToCart = async (dishId: string) => {
    if (!token) throw new Error("Please sign in first.");
    try {
      const nextCart = await apiFetch<CartState>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      }, token);
      setCart(nextCart);
    } catch (e: any) {
      if (String(e.message).includes("Your cart has items from")) {
        const replaced = await apiFetch<CartState>("/api/cart/items", {
          method: "POST",
          body: JSON.stringify({ dish_id: dishId, quantity: 1, replace_restaurant: true }),
        }, token);
        setCart(replaced);
        return;
      }
      throw e;
    }
  };

  const updateCartQty = async (dishId: string, qty: number) => {
    if (!token) return;
    const nextCart = await apiFetch<CartState>(`/api/cart/items/${dishId}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity: qty }),
    }, token);
    setCart(nextCart);
  };

  const clearCart = async () => {
    if (!token) return;
    const nextCart = await apiFetch<CartState>("/api/cart", { method: "DELETE" }, token);
    setCart(nextCart);
  };

  const previewCartOrder = async () => {
    if (!token) return null;
    return apiFetch<any>("/api/orders/preview", { method: "POST", body: JSON.stringify({}) }, token);
  };

  const placeOrder = async (confirmationId: string, confirmHighValue: boolean, secondConfirmationId?: string | null) => {
    if (!token) return;
    const order = await apiFetch<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        confirmation_id: confirmationId,
        confirm_high_value: confirmHighValue,
        second_confirmation_id: secondConfirmationId || undefined,
      }),
    }, token);
    const emptyCart = await apiFetch<CartState>("/api/cart", {}, token);
    setCart(emptyCart);
    setTrackOrderId(order.id);
    setTab("orders");
  };

  const navItems: { id: Tab; label: string; icon: any }[] = [
    { id: "genie", label: "Genie AI", icon: Sparkles },
    { id: "discover", label: "Discover", icon: Compass },
    { id: "orders", label: "Orders", icon: Package },
    { id: "groups", label: "Group", icon: Users },
    { id: "profile", label: "Profile", icon: User },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-surface">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-40 h-16 bg-white/95 backdrop-blur border-b border-zinc-200 px-4 md:px-6 flex items-center justify-between no-print shadow-sm">
        <button onClick={() => setTab("genie")} className="flex items-center gap-2.5 text-left group">
          <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-orange-500 via-brand-500 to-rose-500 flex items-center justify-center text-white shadow-md transition-transform group-hover:scale-105">
            <UtensilsCrossed className="w-5 h-5" />
          </div>
          <div>
            <p className="text-lg font-black text-zinc-900 leading-none tracking-tight">Twiggy</p>
            <p className="text-[10px] font-medium text-zinc-500 mt-0.5">AI Food Ordering</p>
          </div>
        </button>

        <nav className="hidden md:flex items-center gap-1 bg-zinc-100 p-1 rounded-xl">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                  active ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600 hover:text-zinc-900"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? "text-brand-500" : ""}`} />
                {item.label}
              </button>
            );
          })}
        </nav>

        <button
          onClick={() => setCartOpen(true)}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-zinc-900 hover:bg-brand-500 text-white text-xs font-semibold transition"
        >
          <ShoppingBag className="w-4 h-4" />
          <span>Cart</span>
          {cart && cart.item_count > 0 && (
            <span className="bg-brand-500 text-white rounded-full px-1.5 py-0.5 text-[10px] leading-none">
              {cart.item_count}
            </span>
          )}
        </button>
      </header>

      {/* Main Content */}
      <main className="flex-1 pb-20 md:pb-6">
        {booting ? (
          <div className="h-[70vh] flex flex-col items-center justify-center gap-3 text-sm text-zinc-500">
            <RefreshCw className="w-5 h-5 animate-spin text-brand-500" />
            <span>{bootStatus}</span>
          </div>
        ) : !token && tab !== "profile" ? (
          <div className="max-w-md mx-auto mt-16 p-6 bg-white rounded-3xl border border-zinc-200 text-center space-y-3 shadow-card">
            <h2 className="font-bold text-zinc-900">Backend not connected</h2>
            <p className="text-xs text-zinc-500">
              {bootError || `Unable to reach ${API_URL}.`} Free-tier Render instances may take ~30s to wake up.
            </p>
            <div className="flex items-center justify-center gap-2 pt-1">
              <button onClick={bootstrapSession} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white text-xs font-semibold">
                <RefreshCw className="w-3.5 h-3.5" /> Retry Connection
              </button>
              <button onClick={() => setTab("profile")} className="px-4 py-2 rounded-xl border border-zinc-300 text-zinc-700 text-xs font-semibold">
                Open Profile
              </button>
            </div>
          </div>
        ) : (
          <>
            {/* Keep GenieChatView mounted across tab switches to preserve chat history, traces & previews */}
            {token && (
              <div className={tab === "genie" ? "" : "hidden"}>
                <GenieChatView
                  token={token}
                  user={user}
                  weather={weather}
                  timeLabel={timeLabel}
                  onCartUpdate={(c) => setCart(c)}
                  onOrderPlaced={(o) => {
                    setTrackOrderId(o.id);
                    apiFetch<CartState>("/api/cart", {}, token).then(setCart).catch(() => {});
                  }}
                  onTrackOrder={(oid) => {
                    setTrackOrderId(oid);
                    setTab("orders");
                  }}
                />
              </div>
            )}
            {tab === "discover" && token && (
              <DiscoverView token={token} defaultCity={user?.profile.city || "Bengaluru"} onAddDish={addDishToCart} />
            )}
            {tab === "orders" && token && (
              <OrdersView
                token={token}
                initialOrderId={trackOrderId}
                onReordered={() => apiFetch<CartState>("/api/cart", {}, token).then(setCart).catch(() => {})}
              />
            )}
            {tab === "groups" && token && (
              <GroupsView
                token={token}
                onOrderPlaced={() => setTab("orders")}
              />
            )}
            {tab === "profile" && (
              <ProfileView
                token={token}
                user={user}
                onAuth={handleAuth}
                onLogout={handleLogout}
                onUserUpdated={(u) => setUser(u)}
              />
            )}
          </>
        )}
      </main>

      {/* Public Documentation & Eval Links Footer (mounted consistently across ALL tabs) */}
      <footer className="flex flex-wrap items-center justify-between gap-2 px-4 md:px-6 py-3 mb-14 md:mb-0 text-[11px] text-zinc-500 border-t border-zinc-200 bg-white/90 no-print">
        <span className="font-medium text-zinc-600">Twiggy • AI Food Commerce &amp; Remote MCP Ecosystem</span>
        <div className="flex flex-wrap items-center gap-4">
          <a href="https://github.com/Pratyush-Ambast/Twiggy-Genie" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-zinc-900 font-medium">
            GitHub <ExternalLink className="w-3 h-3" />
          </a>
          <a href="https://github.com/Pratyush-Ambast/Twiggy-Genie#readme" target="_blank" rel="noreferrer" className="hover:text-zinc-900">
            README
          </a>
          <a href="https://github.com/Pratyush-Ambast/Twiggy-Genie/blob/main/MCP_SETUP.md" target="_blank" rel="noreferrer" className="hover:text-zinc-900">
            MCP Setup
          </a>
          <a href={`${API_URL}/api/evals/latest`} target="_blank" rel="noreferrer" className="hover:text-zinc-900">
            Latest Evals
          </a>
        </div>
      </footer>

      {/* Mobile Bottom Nav */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-zinc-200 grid grid-cols-5 py-1.5 no-print">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={`flex flex-col items-center gap-0.5 py-1 text-[10px] font-medium ${active ? "text-brand-600" : "text-zinc-500"}`}
            >
              <Icon className="w-4 h-4" />
              {item.label}
            </button>
          );
        })}
      </nav>

      {/* Cart Slide-over Drawer */}
      <CartDrawer
        open={cartOpen}
        onClose={() => setCartOpen(false)}
        cart={cart}
        onUpdateQty={updateCartQty}
        onClear={clearCart}
        onPreview={previewCartOrder}
        onPlaceOrder={placeOrder}
      />
    </div>
  );
}
