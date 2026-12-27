"use client";

import { AlertTriangle, Clock, Plus, Search, Star, X } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Dish, Restaurant } from "@/lib/types";
import { AllergenBadge, DietBadge, SpiceBadge } from "./Badges";
import { CuisineBanner, getCuisineEmoji, getDishEmoji } from "./CuisineVisual";

interface DiscoverViewProps {
  token: string;
  defaultCity: string;
  onAddDish: (dishId: string) => Promise<void>;
}

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"];
const CUISINES = ["", "South Indian", "North Indian", "Biryani", "Chinese", "Street Food", "Healthy", "Seafood", "Desserts"];

export function DiscoverView({ token, defaultCity, onAddDish }: DiscoverViewProps) {
  const [city, setCity] = useState(defaultCity);
  const [cuisine, setCuisine] = useState("");
  const [query, setQuery] = useState("");
  const [openOnly, setOpenOnly] = useState(false);
  const [vegOnly, setVegOnly] = useState(false);
  const [maxPriceBand, setMaxPriceBand] = useState<string>("");
  const [minRating, setMinRating] = useState<string>("");
  const [maxEta, setMaxEta] = useState<string>("");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [recentSearches, setRecentSearches] = useState<string[]>([]);
  const [favIds, setFavIds] = useState<Set<string>>(new Set());
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [respectProfile, setRespectProfile] = useState(false);
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewText, setReviewText] = useState("");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);
  const [loading, setLoading] = useState(false);

  const loadRestaurants = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ city, limit: "60" });
      if (cuisine) params.set("cuisine", cuisine);
      if (query.trim()) params.set("q", query.trim());
      if (openOnly) params.set("open_only", "true");
      if (vegOnly) params.set("veg_only", "true");
      if (maxPriceBand) params.set("max_price_band", maxPriceBand);
      if (minRating) params.set("min_rating", minRating);
      if (maxEta) params.set("max_eta", maxEta);
      const data = await apiFetch<{ restaurants: Restaurant[] }>(`/api/restaurants?${params.toString()}`, {}, token);
      setRestaurants(data.restaurants);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRestaurants();
  }, [city, cuisine, openOnly, vegOnly, maxPriceBand, minRating, maxEta]);

  useEffect(() => {
    if (!token) return;
    apiFetch<{ favourites: { id: string }[] }>("/api/favourites", {}, token)
      .then((d) => setFavIds(new Set(d.favourites.map((f) => f.id))))
      .catch(() => {});
    apiFetch<{ searches: string[] }>("/api/recent-searches", {}, token)
      .then((d) => setRecentSearches(d.searches))
      .catch(() => {});
  }, [token]);

  const openMenu = async (rest: Restaurant, safeOnly = respectProfile) => {
    setSelectedRest(rest);
    setFeedback(null);
    const data = await apiFetch<{ restaurant: Restaurant; dishes: Dish[] }>(
      `/api/restaurants/${rest.id}/menu?respect_profile=${safeOnly}`,
      {},
      token
    );
    setMenu(data.dishes);
  };

  const toggleFav = async (rid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const res = await apiFetch<{ is_favourite: boolean }>(`/api/favourites/${rid}`, { method: "POST" }, token);
    setFavIds((prev) => {
      const next = new Set(prev);
      if (res.is_favourite) next.add(rid);
      else next.delete(rid);
      return next;
    });
  };

  const handleAdd = async (dish: Dish) => {
    setFeedback(null);
    try {
      await onAddDish(dish.id);
      setFeedback({ type: "ok", msg: `Added ${dish.name} to cart.` });
    } catch (e: any) {
      setFeedback({ type: "err", msg: e.message || "Blocked by safety guardrails." });
    }
  };

  const submitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRest) return;
    await apiFetch(`/api/restaurants/${selectedRest.id}/reviews`, {
      method: "POST",
      body: JSON.stringify({ rating: reviewRating, comment: reviewText }),
    }, token);
    setReviewText("");
    setFeedback({ type: "ok", msg: "Review saved! Thank you." });
  };

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6 space-y-5">
      {/* Search & Filters */}
      <div className="bg-white rounded-2xl border border-zinc-200 p-4 shadow-card space-y-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadRestaurants();
          }}
          className="flex flex-wrap gap-2"
        >
          <div className="flex-1 min-w-[200px] flex items-center gap-2 border border-zinc-300 rounded-xl px-3 py-2 bg-surface">
            <Search className="w-4 h-4 text-zinc-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search restaurants or ID (e.g. R001, Dosa, Biryani)…"
              className="w-full bg-transparent outline-none text-sm"
            />
          </div>
          <select value={city} onChange={(e) => setCity(e.target.value)} className="border border-zinc-300 rounded-xl px-3 py-2 text-sm bg-white">
            {CITIES.map((c) => <option key={c}>{c}</option>)}
          </select>
          <label className="flex items-center gap-2 px-3 py-2 rounded-xl border border-zinc-200 text-xs font-medium cursor-pointer bg-zinc-50">
            <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />
            Open only
          </label>
          <label className="flex items-center gap-2 px-3 py-2 rounded-xl border border-emerald-200 text-xs font-medium cursor-pointer bg-emerald-50/70 text-emerald-800">
            <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} />
            Veg only
          </label>
          <select value={maxPriceBand} onChange={(e) => setMaxPriceBand(e.target.value)} className="border border-zinc-300 rounded-xl px-2.5 py-2 text-xs bg-white" aria-label="Max price band">
            <option value="">Any price</option>
            <option value="1">₹ Budget</option>
            <option value="2">₹₹ Moderate</option>
            <option value="3">₹₹₹ Premium</option>
            <option value="4">₹₹₹₹ Fine</option>
          </select>
          <select value={minRating} onChange={(e) => setMinRating(e.target.value)} className="border border-zinc-300 rounded-xl px-2.5 py-2 text-xs bg-white" aria-label="Minimum rating">
            <option value="">Any rating</option>
            <option value="3.5">3.5★+</option>
            <option value="4.0">4.0★+</option>
            <option value="4.5">4.5★+</option>
          </select>
          <select value={maxEta} onChange={(e) => setMaxEta(e.target.value)} className="border border-zinc-300 rounded-xl px-2.5 py-2 text-xs bg-white" aria-label="Max delivery ETA">
            <option value="">Any ETA</option>
            <option value="25">≤ 25 min</option>
            <option value="30">≤ 30 min</option>
            <option value="40">≤ 40 min</option>
            <option value="45">≤ 45 min</option>
          </select>
          <button type="submit" className="px-5 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white text-sm font-semibold">
            Search
          </button>
        </form>

        <div className="flex gap-2 overflow-x-auto pb-1">
          {CUISINES.map((c) => (
            <button
              key={c || "All"}
              onClick={() => setCuisine(c)}
              className={`shrink-0 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold border transition transform hover:-translate-y-0.5 ${
                cuisine === c ? "bg-zinc-900 text-white border-zinc-900 shadow-sm" : "bg-white text-zinc-700 border-zinc-200 hover:border-brand-300"
              }`}
            >
              <span>{c ? getCuisineEmoji(c) : "🍽️"}</span>
              <span>{c || "All Cuisines"}</span>
            </button>
          ))}
        </div>

        {recentSearches.length > 0 && (
          <div className="flex items-center gap-2 flex-wrap text-xs text-zinc-500">
            <span>Recent:</span>
            {recentSearches.slice(0, 5).map((s) => (
              <button key={s} onClick={() => { setQuery(s); }} className="underline hover:text-zinc-900">{s}</button>
            ))}
          </div>
        )}
      </div>

      {/* Restaurant Grid */}
      {loading ? (
        <div className="text-center py-12 text-sm text-zinc-500">Loading restaurants…</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {restaurants.map((r) => (
            <div
              key={r.id}
              onClick={() => openMenu(r)}
              className={`group rounded-2xl border bg-white shadow-card hover:shadow-xl hover:-translate-y-1 transition-all duration-200 cursor-pointer flex flex-col overflow-hidden ${
                r.is_open ? "border-zinc-200 hover:border-brand-300" : "border-zinc-200 opacity-75"
              }`}
            >
              <CuisineBanner
                cuisine={r.cuisine}
                isOpen={r.is_open}
                rating={r.rating}
                etaMinutes={r.eta?.eta_minutes || 25}
                isFav={favIds.has(r.id)}
                injectionDetected={Boolean(r.description_untrusted_meta?.injection_detected)}
                onToggleFav={(e) => toggleFav(r.id, e)}
              />
              <div className="p-4 flex flex-col flex-1 justify-between">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-bold text-zinc-900 group-hover:text-brand-600 transition truncate">{r.name}</h3>
                    <span className="text-[10px] font-mono bg-zinc-100 text-zinc-500 px-1.5 py-0.5 rounded shrink-0">{r.id}</span>
                  </div>
                  <p className="text-xs text-zinc-500 mt-0.5">{r.cuisine} • {"₹".repeat(r.price_band)}</p>
                  <p className="text-xs text-zinc-600 line-clamp-2 mt-2 mb-3">{r.description}</p>
                </div>
                <div className="flex items-center justify-between text-[11px] text-zinc-500 pt-2 border-t border-zinc-100">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5 text-zinc-400" /> {r.open_hours}
                  </span>
                  <span className="font-semibold text-brand-600 group-hover:translate-x-0.5 transition-transform">
                    View menu →
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Menu Modal */}
      {selectedRest && (
        <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-[2px] flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl w-full max-w-3xl max-h-[88vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-zinc-200 flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-zinc-900">{selectedRest.name}</h2>
                <p className="text-xs text-zinc-500">
                  {selectedRest.cuisine} • {selectedRest.city} • {selectedRest.open_hours} • {selectedRest.is_open ? "Open" : "Closed"}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <label className="text-xs flex items-center gap-1.5 bg-emerald-50 border border-emerald-200 text-emerald-800 px-2.5 py-1 rounded-full cursor-pointer">
                  <input
                    type="checkbox"
                    checked={respectProfile}
                    onChange={(e) => {
                      setRespectProfile(e.target.checked);
                      openMenu(selectedRest, e.target.checked);
                    }}
                  />
                  Safe for my profile
                </label>
                <button onClick={() => setSelectedRest(null)} className="p-1.5 rounded-lg hover:bg-zinc-100">
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            {!selectedRest.is_open && (
              <div className="mx-6 mt-3 rounded-xl px-3 py-2 text-xs font-semibold flex items-center gap-2 bg-rose-50 text-rose-700 border border-rose-200">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                Restaurant is closed ({selectedRest.open_hours}) — ordering is disabled.
              </div>
            )}

            {feedback && (
              <div
                className={`mx-6 mt-3 rounded-xl px-3 py-2 text-xs font-medium flex items-center gap-2 ${
                  feedback.type === "ok"
                    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                    : "bg-rose-50 text-rose-700 border border-rose-200"
                }`}
              >
                {feedback.type === "err" && <AlertTriangle className="w-4 h-4 shrink-0" />}
                {feedback.msg}
              </div>
            )}

            <div className="flex-1 overflow-y-auto p-6 space-y-3">
              {menu.map((dish) => (
                <div key={dish.id} className="flex items-center justify-between gap-4 border border-zinc-200 rounded-2xl p-3.5 hover:border-brand-300 hover:bg-brand-50/20 transition">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-12 h-12 shrink-0 rounded-xl bg-gradient-to-br from-orange-50 to-amber-100 border border-amber-200/60 flex items-center justify-center text-2xl select-none">
                      {getDishEmoji(dish.name, dish.veg_type, selectedRest.cuisine)}
                    </div>
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <DietBadge vegType={dish.veg_type} jain={dish.jain_friendly} />
                        <SpiceBadge level={dish.spice_level} />
                        <AllergenBadge allergens={dish.allergens} verified={dish.allergen_info_verified} />
                      </div>
                      <p className="font-semibold text-sm text-zinc-900 truncate">
                        {dish.name} <span className="text-[10px] font-mono text-zinc-400">({dish.id})</span>
                      </p>
                      <p className="text-xs text-zinc-500">
                        ₹{dish.price.toFixed(0)} • {dish.prep_minutes}m prep • ★ {dish.rating}
                      </p>
                    </div>
                  </div>
                  <button
                    disabled={!selectedRest.is_open}
                    title={!selectedRest.is_open ? "Restaurant is closed" : `Add ${dish.name} to cart`}
                    onClick={() => handleAdd(dish)}
                    className="shrink-0 inline-flex items-center gap-1 px-4 py-2 rounded-xl bg-zinc-900 hover:bg-brand-500 disabled:bg-zinc-200 disabled:text-zinc-500 disabled:cursor-not-allowed text-white text-xs font-semibold transition"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add
                  </button>
                </div>
              ))}

              {/* Review form (Bonus G8) */}
              <form onSubmit={submitReview} className="mt-6 border-t border-zinc-200 pt-4 space-y-2">
                <p className="text-xs font-semibold text-zinc-700">Rate {selectedRest.name}</p>
                <div className="flex gap-2">
                  <select value={reviewRating} onChange={(e) => setReviewRating(Number(e.target.value))} className="border border-zinc-300 rounded-lg px-2 py-1.5 text-xs">
                    {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} ★</option>)}
                  </select>
                  <input
                    type="text"
                    value={reviewText}
                    onChange={(e) => setReviewText(e.target.value)}
                    placeholder="Share a quick review…"
                    className="flex-1 border border-zinc-300 rounded-lg px-3 py-1.5 text-xs"
                  />
                  <button type="submit" className="px-3 py-1.5 rounded-lg bg-brand-500 text-white text-xs font-semibold">Post</button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
