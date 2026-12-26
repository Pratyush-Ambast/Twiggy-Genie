"use client";

import { Copy, Plus, ShieldCheck, Trash2, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { GroupOrder } from "@/lib/types";
import { StatusPill } from "./Badges";

export function GroupsView({ token, onOrderPlaced }: { token: string; onOrderPlaced: () => void }) {
  const [groups, setGroups] = useState<GroupOrder[]>([]);
  const [title, setTitle] = useState("Team Lunch");
  const [restaurantId, setRestaurantId] = useState("R001");
  const [inviteCode, setInviteCode] = useState("");
  const [dishInput, setDishInput] = useState("D0001");
  const [msg, setMsg] = useState<string | null>(null);
  const [pendingFinalize, setPendingFinalize] = useState<{ groupId: string; confirmation_id: string; requires_high_value_confirm: boolean } | null>(null);
  const [hvCheck, setHvCheck] = useState(false);

  const load = async () => {
    const data = await apiFetch<{ groups: GroupOrder[] }>("/api/groups", {}, token);
    setGroups(data.groups);
  };

  useEffect(() => {
    if (token) load();
  }, [token]);

  const createGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/api/groups", { method: "POST", body: JSON.stringify({ title, restaurant_id: restaurantId || null }) }, token);
      await load();
      setMsg("Group order created!");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const joinGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/api/groups/join", { method: "POST", body: JSON.stringify({ invite_token: inviteCode.trim() }) }, token);
      setInviteCode("");
      await load();
      setMsg("Joined group order!");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const addItem = async (groupId: string) => {
    setMsg(null);
    try {
      await apiFetch(`/api/groups/${groupId}/items`, { method: "POST", body: JSON.stringify({ dish_id: dishInput.trim(), quantity: 1 }) }, token);
      await load();
      setMsg("Dish added to group cart!");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const removeItem = async (groupId: string, itemId: string) => {
    await apiFetch(`/api/groups/${groupId}/items/${itemId}`, { method: "DELETE" }, token);
    await load();
  };

  const startFinalize = async (groupId: string) => {
    setMsg(null);
    try {
      const res = await apiFetch<any>(`/api/groups/${groupId}/finalize`, { method: "POST", body: "{}" }, token);
      if (res.status === "CONFIRMATION_REQUIRED") {
        setPendingFinalize({ groupId, confirmation_id: res.confirmation_id, requires_high_value_confirm: res.requires_high_value_confirm });
        setHvCheck(false);
      }
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const confirmFinalize = async () => {
    if (!pendingFinalize) return;
    setMsg(null);
    try {
      const res = await apiFetch<any>(
        `/api/groups/${pendingFinalize.groupId}/finalize`,
        {
          method: "POST",
          body: JSON.stringify({ confirmation_id: pendingFinalize.confirmation_id, confirm_high_value: hvCheck }),
        },
        token
      );
      setPendingFinalize(null);
      await load();
      onOrderPlaced();
      setMsg(`Group order placed! Order #${res.order_number}`);
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="max-w-5xl mx-auto p-4 md:p-6 space-y-5">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <form onSubmit={createGroup} className="bg-white rounded-2xl border border-zinc-200 p-5 shadow-card space-y-3">
          <h2 className="font-bold text-zinc-900 flex items-center gap-2"><Users className="w-4 h-4 text-brand-500" /> Create Group Order</h2>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Group title" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" required />
          <input value={restaurantId} onChange={(e) => setRestaurantId(e.target.value)} placeholder="Restaurant ID (e.g. R001)" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" />
          <button type="submit" className="w-full py-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 text-white text-sm font-semibold">Create & Generate Invite Link</button>
        </form>

        <form onSubmit={joinGroup} className="bg-white rounded-2xl border border-zinc-200 p-5 shadow-card space-y-3">
          <h2 className="font-bold text-zinc-900">Join via Invite Token</h2>
          <input value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} placeholder="Paste grp_... invitation token" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm font-mono" required />
          <button type="submit" className="w-full py-2.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-sm font-semibold">Join Group Room</button>
        </form>
      </div>

      {msg && <div className="rounded-xl bg-brand-50 border border-brand-200 px-4 py-2.5 text-sm text-brand-800">{msg}</div>}

      <div className="space-y-4">
        {groups.map((g) => (
          <div key={g.id} className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-bold text-zinc-900">{g.title}</h3>
                  <StatusPill status={g.status} />
                </div>
                <p className="text-xs text-zinc-500">{g.restaurant?.name || "Restaurant flexible"} • {g.city} • {g.members.length} member(s)</p>
              </div>
              {g.invite_token && (
                <button
                  onClick={() => { navigator.clipboard?.writeText(g.invite_token!); setMsg("Invite token copied!"); }}
                  className="inline-flex items-center gap-1.5 text-xs font-mono bg-zinc-100 hover:bg-zinc-200 px-3 py-1.5 rounded-lg"
                >
                  <Copy className="w-3.5 h-3.5" /> {g.invite_token.slice(0, 14)}…
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 font-medium">
                <ShieldCheck className="w-3.5 h-3.5" /> Combined allergen shield: {g.combined_allergens.length ? g.combined_allergens.join(", ") : "None"}
              </span>
              {g.members.map((m, i) => (
                <span key={i} className="px-2.5 py-1 rounded-full bg-zinc-100 text-zinc-700">
                  {m.display_name}{m.is_you ? " (You)" : ""} • {m.diet}
                </span>
              ))}
            </div>

            {g.status === "OPEN" && (
              <div className="flex gap-2">
                <input value={dishInput} onChange={(e) => setDishInput(e.target.value)} placeholder="Dish ID (e.g. D0001)" className="border border-zinc-300 rounded-xl px-3 py-2 text-sm w-40 font-mono" />
                <button onClick={() => addItem(g.id)} className="inline-flex items-center gap-1 px-4 py-2 rounded-xl bg-zinc-900 text-white text-xs font-semibold">
                  <Plus className="w-3.5 h-3.5" /> Add My Item
                </button>
              </div>
            )}

            {g.items.length > 0 && (
              <div className="divide-y divide-zinc-100 border border-zinc-200 rounded-2xl overflow-hidden">
                {g.items.map((it) => (
                  <div key={it.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                    <div>
                      <p className="font-medium text-zinc-900">{it.quantity}× {it.dish_name} <span className="text-[11px] text-zinc-400">({it.dish_id})</span></p>
                      <p className="text-[11px] text-zinc-500">Added by {it.owner_display_name}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-semibold">₹{it.line_total.toFixed(2)}</span>
                      {(it.owned_by_you || g.is_owner) && g.status === "OPEN" && (
                        <button onClick={() => removeItem(g.id, it.id)} className="text-rose-500 hover:text-rose-700">
                          <Trash2 className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {g.contributions.length > 0 && (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {g.contributions.map((c, i) => (
                  <div key={i} className="rounded-xl bg-surface border border-zinc-200 p-3 text-xs">
                    <p className="font-semibold text-zinc-800">{c.display_name}</p>
                    <p className="text-zinc-500">Items ₹{c.items_subtotal.toFixed(2)}</p>
                    <p className="text-brand-600 font-semibold">Est. share ₹{c.estimated_share_with_fees.toFixed(2)}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="flex items-center justify-between pt-2 border-t border-zinc-100">
              <p className="font-bold text-zinc-900">Combined Total: ₹{g.total_amount.toFixed(2)}</p>
              {g.is_owner && g.status === "OPEN" && g.items.length > 0 && (
                <button onClick={() => startFinalize(g.id)} className="px-4 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white text-xs font-semibold">
                  Preview & Finalize Group Order
                </button>
              )}
            </div>

            {pendingFinalize?.groupId === g.id && (
              <div className="rounded-xl border-2 border-brand-500 bg-brand-50 p-4 space-y-2 text-xs">
                <p className="font-semibold text-brand-700">Ready to place group order (ID: {pendingFinalize.confirmation_id.slice(0, 14)}…)</p>
                {pendingFinalize.requires_high_value_confirm && (
                  <label className="flex items-center gap-2 text-amber-900">
                    <input type="checkbox" checked={hvCheck} onChange={(e) => setHvCheck(e.target.checked)} />
                    Explicitly approve total exceeding ₹2,000
                  </label>
                )}
                <button
                  disabled={pendingFinalize.requires_high_value_confirm && !hvCheck}
                  onClick={confirmFinalize}
                  className="px-4 py-2 rounded-lg bg-brand-500 text-white font-semibold disabled:bg-zinc-300"
                >
                  Confirm & Place Group Order
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
