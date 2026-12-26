"use client";

import { Compass, Package, ShoppingBag, Sparkles, User, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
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

  useEffect(() => {
    (async () => {
      try {
        let tok = getStoredToken();
        if (tok) {
          try {
            await hydrateSession(tok);
            setToken(tok);
            setBooting(false);
            return;
          } catch {
            setStoredToken(null);
            tok = null;
          }
        }
        // Automatically provision a fresh safe demo eval session so Genie works immediately!
        const evalRes = await apiFetch<{ token: string }>("/api/eval/token", {
          method: "POST",
          body: JSON.stringify({ diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500 }),
        }, null);
        setStoredToken(evalRes.token);
        setToken(evalRes.token);
        await hydrateSession(evalRes.token);
      } catch {
        // Backend may not be running yet; UI renders clean error notice
      } finally {
        setBooting(false);
      }
    })();
  }, []);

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

  const placeOrder = async (confirmationId: string, confirmHighValue: boolean) => {
    if (!token) return;
    const order = await apiFetch<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id: confirmationId, confirm_high_value: confirmHighValue }),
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
      <header className="sticky top-0 z-40 h-16 bg-white/95 backdrop-blur border-b border-zinc-200 px-4 md:px-6 flex items-center justify-between no-print">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-amber-500 flex items-center justify-center text-white font-black text-lg shadow-sm">
            T
          </div>
          <div>
            <p className="font-extrabold text-zinc-900 leading-none tracking-tight">Twiggy <span className="text-brand-500">+ Genie</span></p>
            <p className="text-[10px] text-zinc-500 mt-0.5">AI Commerce • Remote MCP</p>
          </div>
        </div>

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
          <div className="h-[70vh] flex items-center justify-center text-sm text-zinc-500">
            Connecting to Twiggy Commerce API &amp; MCP Server…
          </div>
        ) : !token && tab !== "profile" ? (
          <div className="max-w-md mx-auto mt-16 p-6 bg-white rounded-3xl border border-zinc-200 text-center space-y-3 shadow-card">
            <h2 className="font-bold text-zinc-900">Backend not connected</h2>
            <p className="text-xs text-zinc-500">
              Start the Commerce API on <code className="font-mono">http://localhost:8000</code> and refresh, or sign in under Profile.
            </p>
            <button onClick={() => setTab("profile")} className="px-4 py-2 rounded-xl bg-brand-500 text-white text-xs font-semibold">
              Open Profile
            </button>
          </div>
        ) : (
          <>
            {tab === "genie" && token && (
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
