import { InfraKitchenApi } from "../../api/InfraKitchenApi";

import { useGraphqlSubscription } from "./useGraphqlSubscription";

const EVENT_STREAM_SUBSCRIPTION = `
  subscription EventStream {
    eventStream {
      event
      payload
      entityId
      entityName
      traceId
      auditLogId
    }
  }
`;

export interface EventStreamMessage {
  event: string;
  payload: Record<string, unknown>;
  entityId: string | null;
  entityName: string | null;
  traceId: string | null;
  auditLogId: string | null;
}

interface UseEventStreamSubscriptionOptions {
  ikApi: InfraKitchenApi;
  enabled: boolean;
  onMessage: (data: EventStreamMessage) => void;
  onError?: (error: unknown) => void;
  /** Called on every connect, including each reconnect. */
  onConnected?: () => void;
}

export function useEventStreamSubscription({
  ikApi,
  enabled,
  onMessage,
  onError,
  onConnected,
}: UseEventStreamSubscriptionOptions): void {
  useGraphqlSubscription<EventStreamMessage>({
    ikApi,
    enabled,
    query: EVENT_STREAM_SUBSCRIPTION,
    field: "eventStream",
    onData: onMessage,
    onError,
    onConnected,
  });
}
