-- Twiggy + Genie — Initial PostgreSQL / Supabase Schema
-- Migration: 001_initial_schema.sql
-- Safe & non-destructive (uses IF NOT EXISTS where applicable).
-- Follows Supabase RLS best practices:
--   - RLS enabled on every table in public schema
--   - Uses TO authenticated / TO anon instead of deprecated auth.role()
--   - Uses (select auth.uid()) = user_id with WITH CHECK on UPDATE policies
--   - Never relies on user_metadata for authorization

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. USERS & PROFILES
CREATE TABLE IF NOT EXISTS public.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT 'Twiggy User',
    is_eval_user BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,
    diet TEXT NOT NULL DEFAULT 'veg' CHECK (diet IN ('veg', 'nonveg', 'jain', 'eggetarian')),
    allergens JSONB NOT NULL DEFAULT '[]'::jsonb,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    default_budget NUMERIC(10, 2) CHECK (default_budget IS NULL OR default_budget > 0),
    preferred_spice_level INT CHECK (preferred_spice_level IS NULL OR preferred_spice_level BETWEEN 0 AND 5),
    language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'hinglish')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.user_addresses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    label TEXT NOT NULL DEFAULT 'Home',
    address_line TEXT NOT NULL,
    city TEXT NOT NULL,
    pincode TEXT DEFAULT '',
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. RESTAURANTS & DISHES (exact dataset IDs preserved: R001-R120, D0001-D3000)
CREATE TABLE IF NOT EXISTS public.restaurants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description TEXT NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    rating NUMERIC(2, 1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
    open_hours TEXT NOT NULL,
    is_open BOOLEAN NOT NULL DEFAULT TRUE,
    price_band INT NOT NULL CHECK (price_band BETWEEN 1 AND 4),
    has_prompt_injection_flag BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.restaurant_hours (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id) ON DELETE CASCADE,
    day_of_week INT NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    open_time TEXT NOT NULL,
    close_time TEXT NOT NULL,
    is_overnight BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (restaurant_id, day_of_week)
);

CREATE TABLE IF NOT EXISTS public.dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly BOOLEAN NOT NULL DEFAULT FALSE,
    spice_level INT NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    allergens JSONB, -- NULL means unknown allergen info (blocked conservatively)
    allergen_info_verified BOOLEAN NOT NULL DEFAULT TRUE,
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    prep_minutes INT NOT NULL CHECK (prep_minutes > 0),
    rating NUMERIC(2, 1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
    is_available BOOLEAN NOT NULL DEFAULT TRUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. CARTS
CREATE TABLE IF NOT EXISTS public.carts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,
    restaurant_id TEXT REFERENCES public.restaurants(id) ON DELETE SET NULL,
    delivery_address_id UUID REFERENCES public.user_addresses(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.cart_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cart_id UUID NOT NULL REFERENCES public.carts(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES public.dishes(id) ON DELETE CASCADE,
    quantity INT NOT NULL CHECK (quantity > 0 AND quantity <= 50),
    unit_price_snapshot NUMERIC(10, 2) NOT NULL CHECK (unit_price_snapshot >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (cart_id, dish_id)
);

-- 4. ORDER CONFIRMATIONS (cryptographic single-use confirmation tokens)
CREATE TABLE IF NOT EXISTS public.order_confirmations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    confirmation_id TEXT UNIQUE NOT NULL,
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    cart_id UUID REFERENCES public.carts(id) ON DELETE SET NULL,
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id),
    cart_snapshot_hash TEXT NOT NULL,
    snapshot_json JSONB NOT NULL,
    expected_total NUMERIC(10, 2) NOT NULL CHECK (expected_total >= 0),
    requires_high_value_confirm BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    order_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. ORDERS & TRACKING
CREATE TABLE IF NOT EXISTS public.orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_number TEXT UNIQUE NOT NULL,
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id),
    group_order_id UUID,
    confirmation_id TEXT UNIQUE REFERENCES public.order_confirmations(confirmation_id),
    idempotency_key TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'PLACED' CHECK (
        status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')
    ),
    subtotal NUMERIC(10, 2) NOT NULL CHECK (subtotal >= 0),
    tax_amount NUMERIC(10, 2) NOT NULL CHECK (tax_amount >= 0),
    delivery_fee NUMERIC(10, 2) NOT NULL CHECK (delivery_fee >= 0),
    total_amount NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    eta_minutes INT NOT NULL CHECK (eta_minutes > 0),
    eta_is_simulated BOOLEAN NOT NULL DEFAULT TRUE,
    distance_km NUMERIC(6, 2) NOT NULL DEFAULT 0,
    delivery_address TEXT NOT NULL,
    delivery_lat DOUBLE PRECISION NOT NULL,
    delivery_lng DOUBLE PRECISION NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    cancellation_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.order_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES public.orders(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES public.dishes(id),
    dish_name TEXT NOT NULL,
    veg_type TEXT NOT NULL,
    jain_friendly BOOLEAN NOT NULL,
    allergens JSONB NOT NULL DEFAULT '[]'::jsonb,
    quantity INT NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    line_total NUMERIC(10, 2) NOT NULL CHECK (line_total >= 0)
);

CREATE TABLE IF NOT EXISTS public.order_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES public.orders(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (
        status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')
    ),
    note TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT 'system',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.delivery_tracking (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL UNIQUE REFERENCES public.orders(id) ON DELETE CASCADE,
    current_status TEXT NOT NULL,
    remaining_minutes INT NOT NULL DEFAULT 0,
    driver_name TEXT,
    current_lat DOUBLE PRECISION,
    current_lng DOUBLE PRECISION,
    progress_percent INT NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    estimated_delivery_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. PREFERENCE MEMORY (Bonus G2)
CREATE TABLE IF NOT EXISTS public.user_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,
    favourite_restaurants JSONB NOT NULL DEFAULT '[]'::jsonb,
    frequent_dishes JSONB NOT NULL DEFAULT '[]'::jsonb,
    preferred_cuisines JSONB NOT NULL DEFAULT '[]'::jsonb,
    spice_preference INT CHECK (spice_preference IS NULL OR spice_preference BETWEEN 0 AND 5),
    average_spend NUMERIC(10, 2) NOT NULL DEFAULT 0,
    common_modifications JSONB NOT NULL DEFAULT '[]'::jsonb,
    order_patterns JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_orders_analyzed INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.preference_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. GROUP ORDERS (Bonus G6)
CREATE TABLE IF NOT EXISTS public.group_orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    owner_user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    restaurant_id TEXT REFERENCES public.restaurants(id),
    city TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'LOCKED', 'ORDERED', 'CANCELLED')),
    final_order_id UUID REFERENCES public.orders(id),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.group_order_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_order_id UUID NOT NULL REFERENCES public.group_orders(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    diet TEXT NOT NULL CHECK (diet IN ('veg', 'nonveg', 'jain', 'eggetarian')),
    allergens JSONB NOT NULL DEFAULT '[]'::jsonb,
    role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('owner', 'member')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (group_order_id, user_id)
);

CREATE TABLE IF NOT EXISTS public.group_order_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_order_id UUID NOT NULL REFERENCES public.group_orders(id) ON DELETE CASCADE,
    member_user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES public.dishes(id),
    dish_name TEXT NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0 AND quantity <= 20),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (group_order_id, member_user_id, dish_id)
);

CREATE TABLE IF NOT EXISTS public.group_invitations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_order_id UUID NOT NULL REFERENCES public.group_orders(id) ON DELETE CASCADE,
    invite_token TEXT UNIQUE NOT NULL,
    created_by UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    max_uses INT NOT NULL DEFAULT 20,
    uses_count INT NOT NULL DEFAULT 0,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. EVALUATIONS (M6)
CREATE TABLE IF NOT EXISTS public.evaluation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    total_intents INT NOT NULL,
    passed_intents INT NOT NULL,
    failed_intents INT NOT NULL,
    allergen_violations INT NOT NULL DEFAULT 0,
    dietary_violations INT NOT NULL DEFAULT 0,
    budget_violations INT NOT NULL DEFAULT 0,
    eta_violations INT NOT NULL DEFAULT 0,
    confirmation_compliance_rate NUMERIC(5, 2) NOT NULL DEFAULT 100.0,
    avg_mcp_calls NUMERIC(6, 2) NOT NULL DEFAULT 0,
    avg_latency_ms NUMERIC(10, 2) NOT NULL DEFAULT 0,
    total_duration_ms NUMERIC(12, 2) NOT NULL DEFAULT 0,
    total_tokens INT,
    estimated_cost_usd NUMERIC(10, 6),
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.evaluation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES public.evaluation_runs(id) ON DELETE CASCADE,
    intent_id INT NOT NULL,
    intent_text TEXT NOT NULL,
    profile_json JSONB NOT NULL,
    expect_json JSONB NOT NULL,
    passed BOOLEAN NOT NULL,
    checks_json JSONB NOT NULL,
    failure_reason TEXT,
    agent_response TEXT NOT NULL,
    mcp_calls_count INT NOT NULL DEFAULT 0,
    latency_ms NUMERIC(10, 2) NOT NULL DEFAULT 0,
    tokens_used INT,
    estimated_cost_usd NUMERIC(10, 6),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. CONVERSATIONS & PRODUCT POLISH (Bonus G8)
CREATE TABLE IF NOT EXISTS public.conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'New order chat',
    context_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.conversation_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.favourites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, restaurant_id)
);

CREATE TABLE IF NOT EXISTS public.recent_searches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- INDEXES
CREATE INDEX IF NOT EXISTS idx_restaurants_city_cuisine_open ON public.restaurants(city, cuisine, is_open);
CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON public.dishes(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dishes_filters ON public.dishes(veg_type, jain_friendly, spice_level, price);
CREATE INDEX IF NOT EXISTS idx_dishes_allergens_gin ON public.dishes USING GIN (allergens);
CREATE INDEX IF NOT EXISTS idx_cart_items_cart ON public.cart_items(cart_id);
CREATE INDEX IF NOT EXISTS idx_orders_user_created ON public.orders(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON public.orders(status);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON public.order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_status_history_order ON public.order_status_history(order_id, created_at);
CREATE INDEX IF NOT EXISTS idx_confirmations_user ON public.order_confirmations(user_id, expires_at);
CREATE INDEX IF NOT EXISTS idx_group_items_group ON public.group_order_items(group_order_id);
CREATE INDEX IF NOT EXISTS idx_group_members_user ON public.group_order_members(user_id);
CREATE INDEX IF NOT EXISTS idx_eval_results_run ON public.evaluation_results(run_id);
CREATE INDEX IF NOT EXISTS idx_conv_messages_conv ON public.conversation_messages(conversation_id, created_at);
CREATE INDEX IF NOT EXISTS idx_reviews_restaurant ON public.reviews(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_recent_searches_user ON public.recent_searches(user_id, created_at DESC);

-- ENABLE RLS ON EVERY TABLE
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_addresses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.restaurants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.restaurant_hours ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dishes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.carts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cart_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.delivery_tracking ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.preference_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_order_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evaluation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evaluation_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversation_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.favourites ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recent_searches ENABLE ROW LEVEL SECURITY;

-- CATALOG TABLES: Read-only public access
DROP POLICY IF EXISTS "Public read restaurants" ON public.restaurants;
CREATE POLICY "Public read restaurants" ON public.restaurants FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "Public read restaurant hours" ON public.restaurant_hours;
CREATE POLICY "Public read restaurant hours" ON public.restaurant_hours FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "Public read dishes" ON public.dishes;
CREATE POLICY "Public read dishes" ON public.dishes FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "Public read reviews" ON public.reviews;
CREATE POLICY "Public read reviews" ON public.reviews FOR SELECT TO anon, authenticated USING (true);

-- USER-OWNED POLICIES (defense in depth alongside FastAPI server-side auth)
DROP POLICY IF EXISTS "Users read own profile row" ON public.users;
CREATE POLICY "Users read own profile row" ON public.users FOR SELECT TO authenticated USING ((select auth.uid()) = id);

DROP POLICY IF EXISTS "Users manage own user_profiles" ON public.user_profiles;
CREATE POLICY "Users manage own user_profiles" ON public.user_profiles FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);
CREATE POLICY "Users update own user_profiles" ON public.user_profiles FOR UPDATE TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own addresses" ON public.user_addresses;
CREATE POLICY "Users select own addresses" ON public.user_addresses FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);
CREATE POLICY "Users insert own addresses" ON public.user_addresses FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "Users update own addresses" ON public.user_addresses FOR UPDATE TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "Users delete own addresses" ON public.user_addresses FOR DELETE TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own carts" ON public.carts;
CREATE POLICY "Users select own carts" ON public.carts FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);
CREATE POLICY "Users update own carts" ON public.carts FOR UPDATE TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own cart_items" ON public.cart_items;
CREATE POLICY "Users select own cart_items" ON public.cart_items FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.carts c WHERE c.id = cart_id AND c.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Users select own orders" ON public.orders;
CREATE POLICY "Users select own orders" ON public.orders FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own order_items" ON public.order_items;
CREATE POLICY "Users select own order_items" ON public.order_items FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.orders o WHERE o.id = order_id AND o.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Users select own order_status_history" ON public.order_status_history;
CREATE POLICY "Users select own order_status_history" ON public.order_status_history FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.orders o WHERE o.id = order_id AND o.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Users select own delivery_tracking" ON public.delivery_tracking;
CREATE POLICY "Users select own delivery_tracking" ON public.delivery_tracking FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.orders o WHERE o.id = order_id AND o.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Users select own confirmations" ON public.order_confirmations;
CREATE POLICY "Users select own confirmations" ON public.order_confirmations FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own preferences" ON public.user_preferences;
CREATE POLICY "Users select own preferences" ON public.user_preferences FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own preference_history" ON public.preference_history;
CREATE POLICY "Users select own preference_history" ON public.preference_history FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own conversations" ON public.conversations;
CREATE POLICY "Users select own conversations" ON public.conversations FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own conversation_messages" ON public.conversation_messages;
CREATE POLICY "Users select own conversation_messages" ON public.conversation_messages FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.conversations c WHERE c.id = conversation_id AND c.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Users select own favourites" ON public.favourites;
CREATE POLICY "Users select own favourites" ON public.favourites FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Users select own recent_searches" ON public.recent_searches;
CREATE POLICY "Users select own recent_searches" ON public.recent_searches FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS "Group members select group_orders" ON public.group_orders;
CREATE POLICY "Group members select group_orders" ON public.group_orders FOR SELECT TO authenticated
    USING (owner_user_id = (select auth.uid()) OR EXISTS (SELECT 1 FROM public.group_order_members m WHERE m.group_order_id = group_orders.id AND m.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Group members select group_order_members" ON public.group_order_members;
CREATE POLICY "Group members select group_order_members" ON public.group_order_members FOR SELECT TO authenticated
    USING (user_id = (select auth.uid()) OR EXISTS (SELECT 1 FROM public.group_orders g WHERE g.id = group_order_members.group_order_id AND g.owner_user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Group members select group_order_items" ON public.group_order_items;
CREATE POLICY "Group members select group_order_items" ON public.group_order_items FOR SELECT TO authenticated
    USING (member_user_id = (select auth.uid()) OR EXISTS (SELECT 1 FROM public.group_order_members m WHERE m.group_order_id = group_order_items.group_order_id AND m.user_id = (select auth.uid())));

DROP POLICY IF EXISTS "Group owners select invitations" ON public.group_invitations;
CREATE POLICY "Group owners select invitations" ON public.group_invitations FOR SELECT TO authenticated
    USING (created_by = (select auth.uid()));
