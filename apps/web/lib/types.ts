export type Diet = "veg" | "nonveg" | "jain" | "eggetarian";

export interface UserProfile {
  diet: Diet;
  allergens: string[];
  city: string;
  default_budget: number | null;
  preferred_spice_level: number | null;
  language: "en" | "hinglish";
}

export interface UserAddress {
  id: string;
  label: string;
  address_line: string;
  city: string;
  pincode: string;
  lat: number;
  lng: number;
  is_default: boolean;
}

export interface UserState {
  id: string;
  email: string;
  full_name: string;
  is_eval_user: boolean;
  profile: UserProfile;
  addresses: UserAddress[];
}

export interface EtaInfo {
  eta_minutes: number;
  prep_minutes: number;
  travel_minutes: number;
  distance_km: number;
  eta_is_simulated: boolean;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  description_untrusted_meta?: { is_untrusted_data: boolean; injection_detected: boolean };
  rating: number;
  user_review_avg?: number | null;
  review_count?: number;
  open_hours: string;
  is_open: boolean;
  within_hours_now?: boolean;
  price_band: number;
  eta?: EtaInfo;
  reviews?: { id: string; rating: number; comment: string; created_at: string }[];
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string | null;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergen_status?: string;
  allergen_info_verified?: boolean;
  price: number;
  prep_minutes: number;
  rating: number;
  is_available: boolean;
  compatible_with_profile?: boolean;
  diet_block_reason?: string | null;
  allergen_block_reason?: string | null;
}

export interface CartItem {
  cart_item_id: string;
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  quantity: number;
  unit_price: number;
  line_total: number;
  allergens: string[] | null;
}

export interface CartState {
  cart_id: string;
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    is_open: boolean;
    rating: number;
  } | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  tax_amount: number;
  delivery_fee: number;
  free_delivery_threshold: number;
  total_amount: number;
  eta: EtaInfo | null;
  delivery_address: { address_line: string; city: string };
  budget: { budget_limit: number | null; exceeds_budget: boolean; requires_high_value_confirm: boolean };
  high_value_order: boolean;
}

export interface ToolTrace {
  tool: string;
  args: Record<string, unknown>;
  status: "ok" | "blocked" | "error";
  duration_ms: number;
  summary: string;
}

export interface OrderPreview {
  confirmation_id: string;
  second_confirmation_id?: string | null;
  expires_at: string;
  requires_high_value_confirm: boolean;
  summary: string;
  cart: CartState;
}

export interface Order {
  id: string;
  order_number: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  status: string;
  subtotal: number;
  tax_amount: number;
  delivery_fee: number;
  total_amount: number;
  eta_minutes: number;
  eta_is_simulated: boolean;
  distance_km: number;
  delivery_address: string;
  items: { dish_id: string; dish_name: string; veg_type: string; jain_friendly: boolean; quantity: number; unit_price: number; line_total: number }[];
  status_history: { status: string; note: string; actor: string; created_at: string }[];
  tracking: { current_status: string; remaining_minutes: number; driver_name: string | null; progress_percent: number; updated_at: string } | null;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  traces?: ToolTrace[];
  preview?: OrderPreview | null;
  order?: Order | null;
  streaming?: boolean;
  provider?: string;
}

export interface GroupOrder {
  id: string;
  title: string;
  city: string;
  status: string;
  is_owner: boolean;
  restaurant: { id: string; name: string; city: string; is_open: boolean } | null;
  members: { display_name: string; role: string; diet: string; allergens: string[]; is_you: boolean }[];
  items: { id: string; dish_id: string; dish_name: string; quantity: number; unit_price: number; line_total: number; owner_display_name: string; owned_by_you: boolean }[];
  contributions: { display_name: string; items_subtotal: number; estimated_share_with_fees: number }[];
  subtotal: number;
  tax_amount: number;
  delivery_fee: number;
  total_amount: number;
  combined_allergens: string[];
  invite_token: string | null;
  final_order_id: string | null;
}
