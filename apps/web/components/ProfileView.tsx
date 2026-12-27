"use client";

import { Brain, LogOut, MapPin, Plus, Save, Shield, Trash2, UserPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Diet, UserState } from "@/lib/types";

interface ProfileViewProps {
  token: string | null;
  user: UserState | null;
  onAuth: (token: string, user?: UserState) => void;
  onLogout: () => void;
  onUserUpdated: (user: UserState) => void;
}

const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "egg", "shellfish", "tree_nut"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"];

export function ProfileView({ token, user, onAuth, onLogout, onUserUpdated }: ProfileViewProps) {
  const [diet, setDiet] = useState<Diet>(user?.profile.diet || "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.profile.allergens || []);
  const [city, setCity] = useState(user?.profile.city || "Bengaluru");
  const [budget, setBudget] = useState(String(user?.profile.default_budget || 500));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [prefs, setPrefs] = useState<any>(null);
  const [addresses, setAddresses] = useState<any[]>([]);
  const [addrLabel, setAddrLabel] = useState("Home");
  const [addrLine, setAddrLine] = useState("");
  const [addrCity, setAddrCity] = useState(user?.profile.city || "Bengaluru");
  const [addrPincode, setAddrPincode] = useState("");
  const [addrDefault, setAddrDefault] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setDiet(user.profile.diet);
      setAllergens(user.profile.allergens);
      setCity(user.profile.city);
      setAddrCity(user.profile.city);
      setBudget(String(user.profile.default_budget || 500));
    }
  }, [user]);

  useEffect(() => {
    if (!token) return;
    apiFetch("/api/preferences", {}, token).then(setPrefs).catch(() => {});
    apiFetch<any[]>("/api/addresses", {}, token).then(setAddresses).catch(() => {});
  }, [token]);

  const addAddress = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !addrLine.trim()) return;
    try {
      await apiFetch("/api/addresses", {
        method: "POST",
        body: JSON.stringify({
          label: addrLabel || "Home",
          address_line: addrLine.trim(),
          city: addrCity,
          pincode: addrPincode.trim() || "560001",
          is_default: addrDefault,
        }),
      }, token);
      const list = await apiFetch<any[]>("/api/addresses", {}, token);
      setAddresses(list);
      setAddrLine("");
      setAddrPincode("");
      setMsg("Delivery address saved!");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const removeAddress = async (id: string) => {
    if (!token) return;
    try {
      await apiFetch(`/api/addresses/${id}`, { method: "DELETE" }, token);
      setAddresses((prev) => prev.filter((a) => a.id !== id));
      setMsg("Address removed.");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async () => {
    if (!token) return;
    const updated = await apiFetch<UserState>("/api/profile", {
      method: "PUT",
      body: JSON.stringify({ diet, allergens, city, default_budget: Number(budget) || 500 }),
    }, token);
    onUserUpdated(updated);
    setMsg("Profile guardrails updated!");
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const path = mode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const res = await apiFetch<{ token: string; user: UserState }>(path, {
        method: "POST",
        body: JSON.stringify(mode === "signup" ? { email, password, full_name: fullName || "Twiggy User", diet, allergens, city, default_budget: Number(budget) || 500 } : { email, password }),
      }, null);
      onAuth(res.token, res.user);
      setMsg(mode === "signup" ? "Account created!" : "Signed in!");
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const generateEvalSession = async () => {
    const res = await apiFetch<{ token: string }>("/api/eval/token", {
      method: "POST",
      body: JSON.stringify({ diet, allergens, city, budget: Number(budget) || 500 }),
    }, null);
    onAuth(res.token);
    setMsg("Fresh eval session token generated!");
  };

  const wipePrefs = async () => {
    if (!token) return;
    await apiFetch("/api/preferences", { method: "DELETE" }, token);
    setPrefs({ favourite_restaurants: [], frequent_dishes: [], preferred_cuisines: [], average_spend: 0, total_orders_analyzed: 0 });
    setMsg("Preference memory cleared.");
  };

  return (
    <div className="max-w-4xl mx-auto p-4 md:p-6 space-y-5">
      {msg && <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-sm text-emerald-800">{msg}</div>}

      {/* Account / Eval Token */}
      {!user ? (
        <div className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-4">
          <div className="flex gap-2">
            <button onClick={() => setMode("login")} className={`px-4 py-1.5 rounded-lg text-sm font-semibold ${mode === "login" ? "bg-zinc-900 text-white" : "bg-zinc-100 text-zinc-700"}`}>Sign In</button>
            <button onClick={() => setMode("signup")} className={`px-4 py-1.5 rounded-lg text-sm font-semibold ${mode === "signup" ? "bg-zinc-900 text-white" : "bg-zinc-100 text-zinc-700"}`}>Create Account</button>
          </div>
          <form onSubmit={handleAuthSubmit} className="space-y-3">
            {mode === "signup" && <input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full name" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" />}
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" required />
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" required />
            <button type="submit" className="w-full py-2.5 rounded-xl bg-brand-500 text-white font-semibold text-sm">{mode === "signup" ? "Sign Up" : "Sign In"}</button>
          </form>
        </div>
      ) : (
        <div className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs text-zinc-500">{user.is_eval_user ? "Evaluation Session" : "Authenticated Account"}</p>
            <h2 className="text-lg font-bold text-zinc-900">{user.full_name}</h2>
            <p className="text-xs font-mono text-zinc-500">{user.email}</p>
          </div>
          <div className="flex gap-2">
            <button onClick={generateEvalSession} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-zinc-300 text-xs font-semibold hover:bg-zinc-50">
              <UserPlus className="w-3.5 h-3.5" /> New Eval Token
            </button>
            <button onClick={onLogout} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-rose-200 text-rose-600 text-xs font-semibold hover:bg-rose-50">
              <LogOut className="w-3.5 h-3.5" /> Sign Out
            </button>
          </div>
        </div>
      )}

      {/* Safety Guardrails */}
      <div className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-4">
        <h3 className="font-bold text-zinc-900 flex items-center gap-2"><Shield className="w-4 h-4 text-brand-500" /> Dietary & Allergen Guardrails</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="text-xs space-y-1">
            <span className="font-medium text-zinc-600">Diet</span>
            <select value={diet} onChange={(e) => setDiet(e.target.value as Diet)} className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm bg-white">
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
            </select>
          </label>
          <label className="text-xs space-y-1">
            <span className="font-medium text-zinc-600">City</span>
            <select value={city} onChange={(e) => setCity(e.target.value)} className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm bg-white">
              {CITIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="text-xs space-y-1">
            <span className="font-medium text-zinc-600">Default Budget (₹)</span>
            <input type="number" value={budget} onChange={(e) => setBudget(e.target.value)} className="w-full border border-zinc-300 rounded-xl px-3 py-2 text-sm" />
          </label>
        </div>
        <div className="space-y-1.5">
          <span className="text-xs font-medium text-zinc-600">Declared Allergens (strictly blocked on backend)</span>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => toggleAllergen(a)}
                className={`px-3 py-1 rounded-full text-xs font-medium border transition ${
                  allergens.includes(a) ? "bg-rose-600 text-white border-rose-600" : "bg-white text-zinc-700 border-zinc-300"
                }`}
              >
                {a.replace("_", " ")}
              </button>
            ))}
          </div>
        </div>
        {user ? (
          <button onClick={handleSave} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-sm font-semibold">
            <Save className="w-4 h-4" /> Save Profile
          </button>
        ) : (
          <button onClick={generateEvalSession} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-zinc-900 text-white text-sm font-semibold">
            <UserPlus className="w-4 h-4" /> Quick Demo Session (/api/eval/token)
          </button>
        )}
      </div>

      {/* Delivery Addresses CRUD (/api/addresses) */}
      {user && (
        <div className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-4">
          <h3 className="font-bold text-zinc-900 flex items-center gap-2"><MapPin className="w-4 h-4 text-brand-500" /> Saved Delivery Addresses</h3>
          {addresses.length > 0 ? (
            <div className="space-y-2">
              {addresses.map((a) => (
                <div key={a.id} className="flex items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-surface px-3.5 py-2.5 text-xs">
                  <div>
                    <p className="font-semibold text-zinc-900">
                      {a.label} {a.is_default && <span className="ml-1 px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700 text-[10px]">Default</span>}
                    </p>
                    <p className="text-zinc-600">{a.address_line}, {a.city} — {a.pincode}</p>
                  </div>
                  <button onClick={() => removeAddress(a.id)} className="p-1.5 rounded-lg text-rose-600 hover:bg-rose-50" title="Delete address">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-zinc-500">No saved addresses yet — orders default to your selected city center.</p>
          )}
          <form onSubmit={addAddress} className="grid grid-cols-1 sm:grid-cols-12 gap-2 pt-1">
            <input value={addrLabel} onChange={(e) => setAddrLabel(e.target.value)} placeholder="Label (Home)" className="sm:col-span-2 border border-zinc-300 rounded-xl px-3 py-2 text-xs" />
            <input value={addrLine} onChange={(e) => setAddrLine(e.target.value)} placeholder="Street / Landmark" className="sm:col-span-4 border border-zinc-300 rounded-xl px-3 py-2 text-xs" required />
            <select value={addrCity} onChange={(e) => setAddrCity(e.target.value)} className="sm:col-span-2 border border-zinc-300 rounded-xl px-2 py-2 text-xs bg-white">
              {CITIES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <input value={addrPincode} onChange={(e) => setAddrPincode(e.target.value)} placeholder="Pincode" className="sm:col-span-2 border border-zinc-300 rounded-xl px-3 py-2 text-xs" />
            <button type="submit" className="sm:col-span-2 inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-zinc-900 hover:bg-brand-500 text-white text-xs font-semibold">
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
            <label className="sm:col-span-12 flex items-center gap-1.5 text-[11px] text-zinc-600 cursor-pointer">
              <input type="checkbox" checked={addrDefault} onChange={(e) => setAddrDefault(e.target.checked)} />
              Set as default delivery address
            </label>
          </form>
        </div>
      )}

      {/* Preference Memory (Bonus G2) */}
      {user && prefs && (
        <div className="bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-zinc-900 flex items-center gap-2"><Brain className="w-4 h-4 text-brand-500" /> Genie Preference Memory</h3>
            <button onClick={wipePrefs} className="inline-flex items-center gap-1 text-xs text-rose-600 hover:underline">
              <Trash2 className="w-3.5 h-3.5" /> Reset Memory
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
            <div className="rounded-xl bg-surface p-3 border border-zinc-200">
              <p className="text-zinc-500">Orders Analyzed</p>
              <p className="text-lg font-bold text-zinc-900">{prefs.total_orders_analyzed}</p>
            </div>
            <div className="rounded-xl bg-surface p-3 border border-zinc-200">
              <p className="text-zinc-500">Avg Spend</p>
              <p className="text-lg font-bold text-zinc-900">₹{Number(prefs.average_spend || 0).toFixed(0)}</p>
            </div>
            <div className="rounded-xl bg-surface p-3 border border-zinc-200">
              <p className="text-zinc-500">Preferred Cuisines</p>
              <p className="font-semibold text-zinc-800">{prefs.preferred_cuisines?.join(", ") || "Learning…"}</p>
            </div>
          </div>
          {prefs.favourite_restaurants?.length > 0 && (
            <div className="text-xs text-zinc-600">
              <strong>Top Restaurants:</strong> {prefs.favourite_restaurants.map((r: any) => `${r.name} (${r.order_count}×)`).join(", ")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
