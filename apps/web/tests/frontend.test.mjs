import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const webRoot = path.resolve(import.meta.dirname, "..");

test("package.json pins patched Next.js 15.x (>=15.5.7) and React 19.1.x (>=19.1.2)", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(webRoot, "package.json"), "utf8"));
  const nextVer = pkg.dependencies.next;
  const reactVer = pkg.dependencies.react;
  assert.match(nextVer, /^15\.5\.(7|8|9|[1-9]\d+)$/, `Expected patched Next 15.5.x, got ${nextVer}`);
  assert.match(reactVer, /^19\.1\.([2-9]|[1-9]\d+)$/, `Expected patched React 19.1.x, got ${reactVer}`);
  assert.equal(pkg.dependencies["react-dom"], reactVer);
});

test("no SUPABASE_SERVICE_ROLE_KEY or GEMINI_API_KEY exposed in frontend source", () => {
  const files = [
    "app/page.tsx",
    "app/layout.tsx",
    "lib/api.ts",
    "lib/types.ts",
    "components/GenieChatView.tsx",
    "components/DiscoverView.tsx",
    "components/OrdersView.tsx",
    "components/GroupsView.tsx",
    "components/ProfileView.tsx",
    "components/CartDrawer.tsx",
  ];
  for (const rel of files) {
    const txt = fs.readFileSync(path.join(webRoot, rel), "utf8");
    assert.ok(!txt.includes("SERVICE_ROLE_KEY"), `Found SERVICE_ROLE_KEY in ${rel}`);
    assert.ok(!txt.includes("GEMINI_API_KEY"), `Found GEMINI_API_KEY in ${rel}`);
    assert.ok(!txt.includes("DATABASE_URL"), `Found DATABASE_URL in ${rel}`);
    assert.ok(!txt.includes("NEXT_PUBLIC_SERVICE_ROLE"), `Found NEXT_PUBLIC_SERVICE_ROLE in ${rel}`);
  }
});

test("all required Genie UI modules exist and include confirmation & SSE hooks", () => {
  const chat = fs.readFileSync(path.join(webRoot, "components/GenieChatView.tsx"), "utf8");
  assert.ok(chat.includes("PreviewConfirmCard"), "Missing order preview confirmation card");
  assert.ok(chat.includes("requires_high_value_confirm"), "Missing >2000 high-value confirmation check");
  assert.ok(chat.includes("useVoiceOrdering"), "Missing voice ordering integration");
  assert.ok(chat.includes("TraceBlock"), "Missing MCP tool trace UI");

  const orders = fs.readFileSync(path.join(webRoot, "components/OrdersView.tsx"), "utf8");
  assert.ok(orders.includes("EventSource"), "Missing SSE EventSource live order tracking");
  assert.ok(orders.includes("simulate-next"), "Missing simulator integration");

  const groups = fs.readFileSync(path.join(webRoot, "components/GroupsView.tsx"), "utf8");
  assert.ok(groups.includes("Combined allergen shield"), "Missing group allergen safety indicator");
});
