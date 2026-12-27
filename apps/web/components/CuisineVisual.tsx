"use client";

import { Heart, ShieldAlert, Star } from "lucide-react";

interface CuisineTheme {
  gradient: string;
  emoji: string;
  accent: string;
  tagline: string;
}

const CUISINE_THEMES: Record<string, CuisineTheme> = {
  "South Indian": {
    gradient: "from-amber-400 via-orange-400 to-yellow-500",
    emoji: "🥞",
    accent: "text-amber-950/20",
    tagline: "Crispy & Aromatic",
  },
  "North Indian": {
    gradient: "from-orange-500 via-red-500 to-amber-500",
    emoji: "🍛",
    accent: "text-red-950/20",
    tagline: "Rich & Spiced",
  },
  Biryani: {
    gradient: "from-amber-600 via-orange-500 to-red-600",
    emoji: "🍲",
    accent: "text-amber-950/20",
    tagline: "Slow-Cooked Dum",
  },
  Chinese: {
    gradient: "from-rose-500 via-red-500 to-orange-500",
    emoji: "🍜",
    accent: "text-rose-950/20",
    tagline: "Wok-Tossed Heat",
  },
  "Street Food": {
    gradient: "from-yellow-400 via-orange-400 to-pink-500",
    emoji: "🌮",
    accent: "text-orange-950/20",
    tagline: "Tangy & Bold",
  },
  Healthy: {
    gradient: "from-emerald-400 via-teal-500 to-green-500",
    emoji: "🥗",
    accent: "text-emerald-950/20",
    tagline: "Fresh & Light",
  },
  Seafood: {
    gradient: "from-sky-500 via-cyan-500 to-blue-600",
    emoji: "🍤",
    accent: "text-sky-950/20",
    tagline: "Coastal Fresh",
  },
  Desserts: {
    gradient: "from-pink-400 via-rose-400 to-fuchsia-500",
    emoji: "🍰",
    accent: "text-pink-950/20",
    tagline: "Sweet Finish",
  },
};

const DEFAULT_THEME: CuisineTheme = {
  gradient: "from-brand-400 via-orange-500 to-amber-500",
  emoji: "🍽️",
  accent: "text-orange-950/20",
  tagline: "Freshly Prepared",
};

export function getCuisineEmoji(cuisine?: string | null): string {
  if (!cuisine) return DEFAULT_THEME.emoji;
  return CUISINE_THEMES[cuisine]?.emoji || DEFAULT_THEME.emoji;
}

export function getDishEmoji(name: string, vegType?: string, cuisine?: string): string {
  const low = name.toLowerCase();
  if (low.includes("biryani")) return "🍲";
  if (low.includes("dosa")) return "🥞";
  if (low.includes("idli")) return "🍚";
  if (low.includes("noodle") || low.includes("hakka")) return "🍜";
  if (low.includes("fried rice")) return "🍛";
  if (low.includes("manchurian")) return "🥢";
  if (low.includes("prawn") || low.includes("fish") || low.includes("crab")) return "🍤";
  if (low.includes("salad") || low.includes("bowl")) return "🥗";
  if (low.includes("gulab") || low.includes("brownie") || low.includes("cake") || low.includes("ice cream") || low.includes("kheer") || low.includes("halwa")) return "🍰";
  if (low.includes("chaat") || low.includes("puri") || low.includes("samosa") || low.includes("pakora") || low.includes("pav")) return "🥟";
  if (low.includes("naan") || low.includes("roti") || low.includes("paratha")) return "🫓";
  if (low.includes("paneer") || low.includes("dal") || low.includes("curry") || low.includes("masala")) return "🍛";
  if (vegType === "egg") return "🍳";
  if (vegType === "nonveg") return "🍗";
  return getCuisineEmoji(cuisine);
}

export function CuisineBanner({
  cuisine,
  isOpen,
  rating,
  etaMinutes,
  isFav,
  injectionDetected,
  onToggleFav,
}: {
  cuisine: string;
  isOpen: boolean;
  rating: number;
  etaMinutes?: number;
  isFav: boolean;
  injectionDetected?: boolean;
  onToggleFav: (e: React.MouseEvent) => void;
}) {
  const theme = CUISINE_THEMES[cuisine] || DEFAULT_THEME;
  return (
    <div className={`relative h-28 w-full rounded-t-2xl bg-gradient-to-br ${theme.gradient} overflow-hidden p-3 flex flex-col justify-between`}>
      {/* Subtle decorative rings */}
      <div className="pointer-events-none absolute -right-6 -top-6 h-24 w-24 rounded-full bg-white/15 blur-[1px]" />
      <div className="pointer-events-none absolute -left-4 -bottom-6 h-20 w-20 rounded-full bg-black/10" />

      {/* Appetizing centerpiece food emoji */}
      <div className="pointer-events-none absolute right-3 bottom-1 text-6xl drop-shadow-md select-none transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6">
        {theme.emoji}
      </div>

      {/* Top row: status + favourite */}
      <div className="relative z-10 flex items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1">
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold shadow-sm backdrop-blur-sm ${
              isOpen ? "bg-white/95 text-emerald-700" : "bg-zinc-900/85 text-rose-300"
            }`}
          >
            {isOpen ? "OPEN" : "CLOSED"}
          </span>
          {injectionDetected && (
            <span
              className="px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100/95 text-amber-900 inline-flex items-center gap-0.5 shadow-sm"
              title="Prompt injection detected & quarantined"
            >
              <ShieldAlert className="w-3 h-3" /> Safe-shield
            </span>
          )}
        </div>
        <button
          onClick={onToggleFav}
          className="p-1.5 rounded-full bg-white/90 hover:bg-white shadow-sm transition transform hover:scale-110"
          aria-label="Toggle favourite"
        >
          <Heart className={`w-3.5 h-3.5 ${isFav ? "fill-rose-500 text-rose-500" : "text-zinc-500"}`} />
        </button>
      </div>

      {/* Bottom row: rating & ETA pills */}
      <div className="relative z-10 flex items-center gap-1.5">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-black/45 backdrop-blur-sm text-white text-[11px] font-bold">
          <Star className="w-3 h-3 fill-amber-300 text-amber-300" /> {rating}
        </span>
        {etaMinutes != null && (
          <span className="px-2 py-0.5 rounded-full bg-white/90 backdrop-blur-sm text-zinc-900 text-[10px] font-semibold shadow-sm">
            ~{etaMinutes} min
          </span>
        )}
      </div>
    </div>
  );
}
