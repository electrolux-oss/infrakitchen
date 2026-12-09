import { useConfig } from "../context/ConfigContext";

/**
 * Whether live updates over WebSockets are on: in this app
 * (`webSocketEnabled`) and on the server (the Websocket feature flag).
 */
export const useLiveUpdates = (): boolean => {
  const { webSocketEnabled, globalConfig } = useConfig();
  return !!webSocketEnabled && !!globalConfig?.websocket;
};
