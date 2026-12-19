import { useEffect, useRef } from "react";

import { createClient } from "graphql-ws";

import { InfraKitchenApi } from "../../api/InfraKitchenApi";

export interface GraphqlSubscriptionHandlers<T> {
  /** Each result's subscription field. Results without it are skipped. */
  onData: (data: T) => void;
  /** The subscription failed, e.g. the server refused it. It is not retried. */
  onError?: (error: unknown) => void;
  /** The server ended the subscription. */
  onComplete?: () => void;
  /** Called on every connect, including each reconnect. */
  onConnected?: () => void;
  /** The socket closed. It reconnects unless the subscription failed or ended. */
  onClosed?: () => void;
}

interface UseGraphqlSubscriptionOptions<
  T,
> extends GraphqlSubscriptionHandlers<T> {
  ikApi: InfraKitchenApi;
  enabled: boolean;
  query: string;
  /** The subscription field, e.g. `eventStream`. */
  field: string;
  variables?: Record<string, unknown>;
}

/**
 * Runs one GraphQL subscription over graphql-ws while `enabled`, on its own
 * connection, which reconnects with backoff (1s, 2s, 4s, … capped at 30s).
 * The subscription starts over when the query or the variables change; the
 * handlers can change on every render.
 */
export function useGraphqlSubscription<T>({
  ikApi,
  enabled,
  query,
  field,
  variables,
  ...handlers
}: UseGraphqlSubscriptionOptions<T>): void {
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;
  // compared by value: callers usually pass a new object on every render
  const variablesKey = JSON.stringify(variables ?? {});

  useEffect(() => {
    if (!enabled) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const client = createClient({
      url: `${protocol}//${window.location.host}/api/graphql`,
      connectionParams: async () => ({ token: await ikApi.getToken() }),
      shouldRetry: () => true,
      retryAttempts: Infinity,
      retryWait: async (retries) => {
        const delay = Math.min(1000 * 2 ** retries, 30_000);
        // eslint-disable-next-line @eslint-react/web-api-no-leaked-timeout -- backoff sleep awaited by graphql-ws; the client is disposed on cleanup
        await new Promise((resolve) => setTimeout(resolve, delay));
      },
      lazy: false,
      on: {
        connected: () => handlersRef.current.onConnected?.(),
        closed: () => handlersRef.current.onClosed?.(),
      },
    });

    const unsubscribe = client.subscribe(
      { query, variables: JSON.parse(variablesKey) },
      {
        next: ({ data }) => {
          const value = (data as Record<string, T | null> | null | undefined)?.[
            field
          ];
          if (value !== undefined && value !== null) {
            handlersRef.current.onData(value);
          }
        },
        error: (error) => handlersRef.current.onError?.(error),
        complete: () => handlersRef.current.onComplete?.(),
      },
    );

    return () => {
      unsubscribe();
      void client.dispose();
    };
  }, [ikApi, enabled, query, field, variablesKey]);
}
