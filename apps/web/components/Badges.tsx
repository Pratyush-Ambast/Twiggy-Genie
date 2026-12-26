"use client";

import { AlertTriangle, Flame, Leaf, ShieldCheck } from "lucide-react";

export function DietBadge({ vegType, jain }: { vegType: string; jain?: boolean }) {
  if (jain) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-purple-50 border border-purple-200 px-2 py-0.5 text-[11px] font-medium text-purple-700">
        <Leaf className="w-3 h-3" /> Jain
      </span>
    );
  }
  const styles =
    vegType === "veg"
      ? "bg-emerald-50 border-emerald-200 text-emerald-700"
      : vegType === "egg"
      ? "bg-amber-50 border-amber-200 text-amber-700"
      : "bg-rose-50 border-rose-200 text-rose-700";
  const dot =
    vegType === "veg" ? "bg-emerald-600" : vegType === "egg" ? "bg-amber-500" : "bg-rose-600";
  const label = vegType === "veg" ? "Veg" : vegType === "egg" ? "Egg" : "Non-Veg";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${styles}`}>
      <span className={`w-2 h-2 rounded-full ${dot}`} />
      {label}
    </span>
  );
}

export function SpiceBadge({ level }: { level: number }) {
  const count = Math.max(0, Math.min(5, level));
  if (count === 0) {
    return <span className="text-[11px] text-zinc-500 bg-zinc-100 rounded-full px-2 py-0.5">No spice</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5 rounded-full bg-orange-50 border border-orange-200 px-2 py-0.5 text-[11px] font-medium text-orange-700">
      <Flame className="w-3 h-3 fill-orange-500 text-orange-500" />
      {count}/5
    </span>
  );
}

export function AllergenBadge({ allergens, verified = true }: { allergens: string[] | null; verified?: boolean }) {
  if (!verified || allergens === null) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-300 px-2 py-0.5 text-[11px] font-medium text-amber-900">
        <AlertTriangle className="w-3 h-3" /> Allergens unknown
      </span>
    );
  }
  if (allergens.length === 0) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 border border-teal-200 px-2 py-0.5 text-[11px] font-medium text-teal-700">
        <ShieldCheck className="w-3 h-3" /> None declared
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 border border-rose-200 px-2 py-0.5 text-[11px] font-medium text-rose-700">
      <AlertTriangle className="w-3 h-3" /> {allergens.join(", ")}
    </span>
  );
}

export function StatusPill({ status }: { status: string }) {
  const map: Record<string, string> = {
    PLACED: "bg-blue-50 text-blue-700 border-blue-200",
    ACCEPTED: "bg-indigo-50 text-indigo-700 border-indigo-200",
    PREPARING: "bg-amber-50 text-amber-700 border-amber-200",
    OUT_FOR_DELIVERY: "bg-orange-50 text-orange-700 border-orange-200",
    DELIVERED: "bg-emerald-50 text-emerald-700 border-emerald-200",
    CANCELLED: "bg-rose-50 text-rose-700 border-rose-200",
    OPEN: "bg-emerald-50 text-emerald-700 border-emerald-200",
    ORDERED: "bg-blue-50 text-blue-700 border-blue-200",
  };
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${map[status] || "bg-zinc-100 text-zinc-700 border-zinc-200"}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}
