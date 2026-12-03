import { useEffect, useRef } from "react";

import { Client, createClient } from "graphql-ws";

import { InfraKitchenApi } from "../../api/InfraKitchenApi";
import { AI_CHAT_STREAM_SUBSCRIPTION } from "../graphql";
import { AiChatStreamEvent } from "../types";

interface UseAiChatStreamOptions {
  ikApi: InfraKitchenApi;
  conversationId: string | null;
  enabled: boolean;
  onEvent: (event: AiChatStreamEvent) => void;
  /** Called on every (re)connect, so the caller can reload what it missed. */
  onConnected?: () => void;
}

/**
 * Subscribes to the progress of AI responses in a conversation over
 * graphql-ws. Events are display-only; stored messages are the source of
 * truth, so the caller reloads them after a reconnect.
 */
export function useAiChatStream({
  ikApi,
  conversationId,
  enabled,
  onEvent,
  onConnected,
}: UseAiChatStreamOptions): void {
  const clientRef = useRef<Client | null>(null);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const onConnectedRef = useRef(onConnected);
  onConnectedRef.current = onConnected;

  useEffect(() => {
    if (!enabled || !conversationId) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const client = createClient({
      url: `${protocol}//${window.location.host}/api/graphql`,
      connectionParams: async () => ({ token: await ikApi.getToken() }),
      shouldRetry: () => true,
      retryAttempts: Infinity,
      retryWait: async (retries) => {
        // Exponential backoff: 1s, 2s, 4s, … capped at 30s
        const delay = Math.min(1000 * 2 ** retries, 30_000);
        await new Promise((resolve) => setTimeout(resolve, delay));
      },
      lazy: false,
      on: { connected: () => onConnectedRef.current?.() },
    });
    clientRef.current = client;

    const unsubscribe = client.subscribe(
      { query: AI_CHAT_STREAM_SUBSCRIPTION, variables: { conversationId } },
      {
        next: ({ data }) => {
          const event = (data as { aiChatStream?: AiChatStreamEvent })
            ?.aiChatStream;
          if (event) onEventRef.current(event);
        },
        error: () => {
          // reconnects are handled by the client; stored messages fill gaps
        },
        complete: () => {},
      },
    );

    return () => {
      unsubscribe();
      client.dispose();
      clientRef.current = null;
    };
  }, [ikApi, conversationId, enabled]);
}
