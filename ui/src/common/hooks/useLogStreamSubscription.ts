import { InfraKitchenApi } from "../../api/InfraKitchenApi";

import { useGraphqlSubscription } from "./useGraphqlSubscription";

const LOG_STREAM_SUBSCRIPTION = `
  subscription LogStream($entityName: String!, $entityId: String!) {
    logStream(entityName: $entityName, entityId: $entityId) {
      data
      level
    }
  }
`;

interface UseLogStreamSubscriptionOptions {
  ikApi: InfraKitchenApi;
  entityName: string;
  entityId: string;
  enabled: boolean;
  onMessage: (data: string, level?: string) => void;
  onError?: (error: unknown) => void;
}

/** Streams the log lines of an entity as they are written. */
export function useLogStreamSubscription({
  ikApi,
  entityName,
  entityId,
  enabled,
  onMessage,
  onError,
}: UseLogStreamSubscriptionOptions): void {
  useGraphqlSubscription<{ data?: string; level?: string }>({
    ikApi,
    enabled: enabled && !!entityName && !!entityId,
    query: LOG_STREAM_SUBSCRIPTION,
    field: "logStream",
    variables: { entityName, entityId },
    onData: (log) => {
      if (log.data !== undefined) onMessage(log.data, log.level);
    },
    onError,
  });
}
