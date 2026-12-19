import { InfraKitchenApi } from "../../api/InfraKitchenApi";

import { useGraphqlSubscription } from "./useGraphqlSubscription";

const NOTIFICATION_STREAM_SUBSCRIPTION = `
  subscription NotificationStream {
    notificationStream {
      id
      msg
      title
      status
      eventType
      entityType
      entityId
      entityName
      createdAt
    }
  }
`;

export interface NotificationMessage {
  id: string | null;
  msg: string;
  title: string | null;
  status: string;
  eventType: string | null;
  entityType: string | null;
  entityId: string | null;
  entityName: string | null;
  createdAt: string | null;
}

interface UseNotificationSubscriptionOptions {
  ikApi: InfraKitchenApi;
  enabled: boolean;
  onMessage: (data: NotificationMessage) => void;
  onError?: (error: unknown) => void;
}

/** Streams the signed-in user's in-app notifications as they are sent. */
export function useNotificationSubscription({
  ikApi,
  enabled,
  onMessage,
  onError,
}: UseNotificationSubscriptionOptions): void {
  useGraphqlSubscription<NotificationMessage>({
    ikApi,
    enabled,
    query: NOTIFICATION_STREAM_SUBSCRIPTION,
    field: "notificationStream",
    onData: onMessage,
    onError,
  });
}
