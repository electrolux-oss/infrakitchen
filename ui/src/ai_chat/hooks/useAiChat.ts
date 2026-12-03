import { useCallback, useEffect, useRef, useState } from "react";

import { useConfig } from "../../common/context/ConfigContext";
import { notifyError } from "../../common/hooks/useNotification";
import {
  AI_CHAT_MESSAGES_QUERY,
  AI_CONVERSATION_QUERY,
  CANCEL_AI_CHAT_TURN,
  SEND_AI_CHAT_MESSAGE,
} from "../graphql";
import {
  AiChatMessage,
  AiChatStreamEvent,
  AiChatTurn,
  AiConversation,
  AiDraftBlock,
  AiEntityRef,
} from "../types";

import { useAiChatStream } from "./useAiChatStream";

const PAGE_SIZE = 200;
const POLL_INTERVAL_MS = 1500;

export type ToolRunState = "running" | "done" | "error";

export interface LiveNotice {
  level: string;
  text: string;
}

interface SendArgs {
  text: string;
  integrationId?: string | null;
  model?: string | null;
}

interface SendResult {
  conversation: AiConversation;
  turn: AiChatTurn;
  userMessage: AiChatMessage;
}

/** Messages in `seq` order, each once. Loads can overlap and arrive out of order. */
const mergeMessages = (
  previous: AiChatMessage[],
  loaded: AiChatMessage[],
): AiChatMessage[] => {
  const known = new Set(previous.map((message) => message.id));
  const added = loaded.filter((message) => !known.has(message.id));
  if (added.length === 0) return previous;
  return [...previous, ...added].sort((a, b) => a.seq - b.seq);
};

/**
 * State of one conversation: stored messages plus what the AI is writing
 * right now. Streamed events only build drafts; once a step is stored
 * (`message_saved`) the drafts are dropped and the stored message is shown.
 * Without WebSockets the conversation is polled while a response runs.
 * The newest page of messages is loaded first; `loadOlder` loads the page
 * before it.
 */
export const useAiChat = (conversationId: string | null) => {
  const { ikApi, webSocketEnabled, globalConfig } = useConfig();
  const streaming = !!webSocketEnabled && !!globalConfig?.websocket;

  const [conversation, setConversation] = useState<AiConversation | null>(null);
  const [messages, setMessages] = useState<AiChatMessage[]>([]);
  const [drafts, setDrafts] = useState<AiDraftBlock[]>([]);
  const [notices, setNotices] = useState<LiveNotice[]>([]);
  const [toolStates, setToolStates] = useState<Record<string, ToolRunState>>(
    {},
  );
  const [liveEntities, setLiveEntities] = useState<
    Record<string, AiEntityRef[]>
  >({});
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [hasOlder, setHasOlder] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);

  // newest and oldest stored message shown
  const lastSeqRef = useRef<number | null>(null);
  const firstSeqRef = useRef<number | null>(null);
  const eventSeqRef = useRef<Record<string, number>>({});
  const conversationIdRef = useRef(conversationId);
  conversationIdRef.current = conversationId;

  const clearLive = useCallback(() => {
    setDrafts([]);
    setNotices([]);
  }, []);

  const loadConversation = useCallback(async () => {
    const id = conversationIdRef.current;
    if (!id) return;
    const response = await ikApi.graphqlRequest<{
      aiConversation: AiConversation;
    }>(AI_CONVERSATION_QUERY, { id });
    if (conversationIdRef.current === id) {
      setConversation(response.aiConversation);
    }
  }, [ikApi]);

  const showMessages = useCallback((loaded: AiChatMessage[]) => {
    if (loaded.length === 0) return;
    const first = loaded[0].seq;
    const last = loaded[loaded.length - 1].seq;
    firstSeqRef.current = Math.min(firstSeqRef.current ?? first, first);
    lastSeqRef.current = Math.max(lastSeqRef.current ?? last, last);
    setMessages((previous) => mergeMessages(previous, loaded));
  }, []);

  /**
   * Stored messages after the last one shown: the newest page at first, then
   * every newer message, page by page.
   */
  const loadMessages = useCallback(async () => {
    const id = conversationIdRef.current;
    if (!id) return;
    const initial = lastSeqRef.current === null;
    for (;;) {
      const response = await ikApi.graphqlRequest<{
        aiChatMessages: AiChatMessage[];
      }>(AI_CHAT_MESSAGES_QUERY, {
        conversationId: id,
        afterSeq: lastSeqRef.current,
        limit: PAGE_SIZE,
      });
      if (conversationIdRef.current !== id) return;
      const loaded = response.aiChatMessages;
      showMessages(loaded);
      if (initial) {
        // a full newest page: there may be older messages
        setHasOlder(loaded.length === PAGE_SIZE);
        return;
      }
      if (loaded.length < PAGE_SIZE) return;
    }
  }, [ikApi, showMessages]);

  /** The page of stored messages before the oldest one shown. */
  const loadOlder = useCallback(async () => {
    const id = conversationIdRef.current;
    const beforeSeq = firstSeqRef.current;
    if (!id || beforeSeq === null) return;
    setLoadingOlder(true);
    try {
      const response = await ikApi.graphqlRequest<{
        aiChatMessages: AiChatMessage[];
      }>(AI_CHAT_MESSAGES_QUERY, {
        conversationId: id,
        beforeSeq,
        limit: PAGE_SIZE,
      });
      if (conversationIdRef.current !== id) return;
      showMessages(response.aiChatMessages);
      setHasOlder(response.aiChatMessages.length === PAGE_SIZE);
    } catch (error) {
      notifyError(error);
    } finally {
      setLoadingOlder(false);
    }
  }, [ikApi, showMessages]);

  const refresh = useCallback(async () => {
    try {
      await Promise.all([loadConversation(), loadMessages()]);
    } catch (error) {
      notifyError(error);
    }
  }, [loadConversation, loadMessages]);

  // a different conversation: start over
  useEffect(() => {
    setConversation(null);
    setMessages([]);
    setToolStates({});
    setLiveEntities({});
    setHasOlder(false);
    clearLive();
    lastSeqRef.current = null;
    firstSeqRef.current = null;
    eventSeqRef.current = {};
    if (!conversationId) return;
    setLoading(true);
    void refresh().finally(() => setLoading(false));
  }, [conversationId, refresh, clearLive]);

  const handleEvent = useCallback(
    (event: AiChatStreamEvent) => {
      // events of one response are numbered; a gap means some were lost
      const previousSeq = eventSeqRef.current[event.turnId];
      eventSeqRef.current[event.turnId] = event.seq;
      if (previousSeq !== undefined && event.seq > previousSeq + 1) {
        clearLive();
        void loadMessages().catch(() => {});
      }

      const key = `${event.turnId}:${event.step}:${event.blockIndex}`;
      switch (event.type) {
        case "turn_started":
          void loadConversation().catch(() => {});
          break;
        case "block_start":
          setDrafts((previous) =>
            previous.some((draft) => draft.key === key)
              ? previous
              : [
                  ...previous,
                  {
                    key,
                    kind: (event.kind as AiDraftBlock["kind"]) ?? "text",
                    text: "",
                    toolCallId: event.toolCallId,
                    toolName: event.toolName,
                    readOnly: event.readOnly,
                  },
                ],
          );
          break;
        case "delta":
          // deltas of a block whose start was missed are skipped; the stored
          // message shows the whole block once the step is saved
          setDrafts((previous) =>
            previous.map((draft) =>
              draft.key === key
                ? { ...draft, text: draft.text + (event.text ?? "") }
                : draft,
            ),
          );
          break;
        case "reset":
          setDrafts((previous) =>
            previous.filter(
              (draft) =>
                !draft.key.startsWith(`${event.turnId}:${event.step}:`),
            ),
          );
          break;
        case "notice":
          setNotices((previous) => [
            ...previous,
            { level: event.level ?? "info", text: event.text ?? "" },
          ]);
          break;
        case "tool_started":
          if (event.toolCallId) {
            const id = event.toolCallId;
            setToolStates((previous) => ({ ...previous, [id]: "running" }));
          }
          break;
        case "tool_finished":
          if (event.toolCallId) {
            const id = event.toolCallId;
            setToolStates((previous) => ({
              ...previous,
              [id]: event.isError ? "error" : "done",
            }));
            setLiveEntities((previous) => ({
              ...previous,
              [id]: event.entities ?? [],
            }));
          }
          break;
        case "message_saved":
          clearLive();
          void loadMessages().catch(() => {});
          break;
        case "turn_finished":
          clearLive();
          setToolStates({});
          void refresh();
          break;
      }
    },
    [clearLive, loadConversation, loadMessages, refresh],
  );

  useAiChatStream({
    ikApi,
    conversationId,
    enabled: streaming,
    onEvent: handleEvent,
    onConnected: () => void refresh(),
  });

  const activeTurn = conversation?.activeTurn ?? null;

  // without WebSockets, poll while a response runs
  useEffect(() => {
    if (streaming || !activeTurn) return;
    const timer = setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [streaming, activeTurn, refresh]);

  const send = useCallback(
    async ({
      text,
      integrationId,
      model,
    }: SendArgs): Promise<AiConversation | null> => {
      setSending(true);
      try {
        const response = await ikApi.graphqlRequest<{
          sendAiChatMessage: SendResult;
        }>(SEND_AI_CHAT_MESSAGE, {
          input: {
            text,
            conversationId: conversationIdRef.current,
            integrationId: integrationId || null,
            // null keeps the conversation's model, "" goes back to the default
            model: model ?? null,
          },
        });
        const result = response.sendAiChatMessage;
        if (conversationIdRef.current === result.conversation.id) {
          setConversation(result.conversation);
          void loadMessages().catch(() => {});
        }
        return result.conversation;
      } catch (error) {
        notifyError(error);
        return null;
      } finally {
        setSending(false);
      }
    },
    [ikApi, loadMessages],
  );

  const cancel = useCallback(async () => {
    if (!activeTurn) return;
    try {
      await ikApi.graphqlRequest(CANCEL_AI_CHAT_TURN, {
        turnId: activeTurn.id,
      });
    } catch (error) {
      notifyError(error);
    }
  }, [ikApi, activeTurn]);

  return {
    conversation,
    messages,
    drafts,
    notices,
    toolStates,
    liveEntities,
    activeTurn,
    loading,
    sending,
    streaming,
    hasOlder,
    loadingOlder,
    send,
    cancel,
    refresh,
    loadOlder,
  };
};
