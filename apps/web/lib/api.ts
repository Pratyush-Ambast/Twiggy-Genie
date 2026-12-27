export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("twiggy_token");
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem("twiggy_token", token);
  else window.localStorage.removeItem("twiggy_token");
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const authToken = token !== undefined ? token : getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (authToken) {
    headers["Authorization"] = `Bearer ${authToken}`;
  }
  const resp = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const msg = (data as { message?: string; detail?: string }).message || (data as { detail?: string }).detail || `HTTP ${resp.status}`;
    throw new Error(msg);
  }
  return data as T;
}

export interface StreamCallbacks {
  onTrace?: (trace: any) => void;
  onToken?: (text: string) => void;
  onCart?: (cart: any) => void;
  onPreview?: (preview: any) => void;
  onOrder?: (order: any) => void;
  onDone?: (payload: any) => void;
  onError?: (err: string) => void;
}

export async function streamGenieChat(
  body: Record<string, unknown>,
  token: string,
  callbacks: StreamCallbacks
): Promise<void> {
  const resp = await fetch(`${API_URL}/api/agent/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const errText = await resp.text().catch(() => "Stream failed");
    callbacks.onError?.(errText);
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatchFrame = (frame: string) => {
    let eventName = "message";
    let dataStr = "";
    for (const line of frame.split(/\r?\n/)) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
    }
    if (!dataStr) return;
    try {
      const parsed = JSON.parse(dataStr);
      if (eventName === "tool_trace") callbacks.onTrace?.(parsed);
      else if (eventName === "token") callbacks.onToken?.(parsed.text || "");
      else if (eventName === "cart_update") callbacks.onCart?.(parsed);
      else if (eventName === "preview") callbacks.onPreview?.(parsed);
      else if (eventName === "order_update") callbacks.onOrder?.(parsed);
      else if (eventName === "done") callbacks.onDone?.(parsed);
      else if (eventName === "error") callbacks.onError?.(parsed.message || "Error");
    } catch {
      // ignore malformed chunk
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      if (buffer.trim()) dispatchFrame(buffer);
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() || "";

    for (const frame of frames) {
      dispatchFrame(frame);
    }
  }
}
