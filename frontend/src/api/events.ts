import { buildAuthHeaders, getApiBaseUrl } from "./client";
import type { ChangeEventPayload } from "./types";

export interface SubscribeEventsOptions {
  signal: AbortSignal;
  onEvent: (event: ChangeEventPayload) => void;
  onConnectionChange?: (connected: boolean) => void;
}

export async function subscribeToChangeEvents({
  signal,
  onEvent,
  onConnectionChange,
}: SubscribeEventsOptions): Promise<void> {
  let attempt = 0;

  while (!signal.aborted) {
    try {
      const response = await fetch(`${getApiBaseUrl()}/api/events`, {
        method: "GET",
        headers: {
          Accept: "text/event-stream",
          ...buildAuthHeaders(),
        },
        signal,
      });

      if (!response.ok || !response.body) {
        onConnectionChange?.(false);
        throw new Error(`SSE connection returned HTTP ${response.status}`);
      }

      attempt = 0;
      onConnectionChange?.(true);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!signal.aborted) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        // Normalize CRLF to LF before splitting SSE event frames
        const normalized = buffer.replace(/\r\n/g, "\n");
        const frames = normalized.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const lines = frame.split("\n");
          let eventType = "message";
          const dataLines: string[] = [];

          for (const line of lines) {
            if (!line || line.startsWith(":")) continue;
            if (line.startsWith("event:")) {
              eventType = line.slice("event:".length).trim();
            } else if (line.startsWith("data:")) {
              dataLines.push(line.slice("data:".length).trimStart());
            }
          }

          if (eventType === "change" && dataLines.length > 0) {
            try {
              const parsed = JSON.parse(dataLines.join("\n")) as ChangeEventPayload;
              onEvent(parsed);
            } catch {
              // Ignore malformed SSE event payload
            }
          }
        }
      }
    } catch {
      onConnectionChange?.(false);
      if (signal.aborted) break;
    }

    const delayMs = Math.min(1000 * Math.pow(2, attempt), 10000);
    attempt += 1;
    await new Promise<void>((resolve) => {
      const timer = window.setTimeout(resolve, delayMs);
      signal.addEventListener(
        "abort",
        () => {
          window.clearTimeout(timer);
          resolve();
        },
        { once: true }
      );
    });
  }
}
