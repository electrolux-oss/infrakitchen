import { useCallback, useEffect, useRef, useState } from "react";

import { useConfig } from "../../common/context/ConfigContext";
import { useGraphqlSubscription } from "../../common/hooks/useGraphqlSubscription";
import { useLiveUpdates } from "../../common/hooks/useLiveUpdates";
import { notifyError } from "../../common/hooks/useNotification";
import {
  AI_ASSIST_MESSAGES_QUERY,
  AI_ASSIST_STREAM_SUBSCRIPTION,
  AI_CONVERSATION_QUERY,
  CANCEL_AI_ASSIST_TURN,
  SEND_AI_ASSIST_MESSAGE,
} from "../graphql";
import {
  AiAssistMessage,
  AiAssistStreamEvent,
  AiAssistTurn,
  AiConversation,
  AiDraftBlock,
  AiEntityRef,
  LiveNotice,
  ToolRunState,
} from "../types";

// the most messages the server returns per request (`aiAssistMessages`)
const PAGE_SIZE = 200;
// a running response is polled this often without live updates,
const POLL_INTERVAL_MS = 1500;
// and checked this often with them: live updates can be lost
const LIVE_CHECK_INTERVAL_MS = 5000;

interface SendArgs {
  text: string;
  integrationId?: string | null;
}

interface SendResult {
  conversation: AiConversation;
  turn: AiAssistTurn;
  userMessage: AiAssistMessage;
}

/** Messages in `seq` order, each once. Loads can overlap and arrive out of order. */
const mergeMessages = (
  previous: AiAssistMessage[],
  loaded: AiAssistMessage[],
): AiAssistMessage[] => {
  const known = new Set(previous.map((message) => message.id));
  const added = loaded.filter((message) => !known.has(message.id));
  if (added.length === 0) return previous;
  return [...previous, ...added].sort((a, b) => a.seq - b.seq);
};

/**
 * State of one conversation: stored messages plus what the AI is writing
 * right now. Streamed events build drafts; when a step is stored
 * (`message_saved`), its drafts are dropped once the stored message is
 * loaded. While a response runs, the conversation is also polled: often
 * without live updates, and now and then with them, as events can be lost.
 */
export const useAiAssist = (conversationId: string | null) => {
  const { ikApi } = useConfig();
  const streaming = useLiveUpdates();

  const [conversation, setConversation] = useState<AiConversation | null>(null);
  const [messages, setMessages] = useState<AiAssistMessage[]>([]);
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
  const [streamLive, setStreamLive] = useState(false);

  // the conversation loads are for; changed together with the state below
  const conversationIdRef = useRef<string | null>(null);
  // goes up when another conversation opens: loads started before are dropped
  const generationRef = useRef(0);
  // conversation reads can return out of order: a read is shown only if it
  // was sent after the one shown
  const conversationReadRef = useRef(0);
  const shownReadRef = useRef(0);
  // newest stored message shown
  const lastSeqRef = useRef(0);
  const eventSeqRef = useRef<Record<string, number>>({});
  // keys of the drafts and notices shown. Events arrive in order, so when a
  // step is saved, the keys of its blocks are the ones here.
  const liveKeysRef = useRef<Set<string>>(new Set());
  const connectedBeforeRef = useRef(false);

  /** Drop the drafts and notices whose key `matches`, or all of them. */
  const dropLive = useCallback((matches?: (key: string) => boolean) => {
    const keep = (item: { key: string }) =>
      matches !== undefined && !matches(item.key);
    setDrafts((previous) => previous.filter(keep));
    setNotices((previous) => previous.filter(keep));
    for (const key of [...liveKeysRef.current]) {
      if (!matches || matches(key)) liveKeysRef.current.delete(key);
    }
  }, []);

  /** Reads the conversation. The function it returns shows what was read. */
  const readConversation = useCallback(async (): Promise<() => void> => {
    const id = conversationIdRef.current;
    if (!id) return () => {};
    const generation = generationRef.current;
    const read = ++conversationReadRef.current;
    const response = await ikApi.graphqlRequest<{
      aiConversation: AiConversation;
    }>(AI_CONVERSATION_QUERY, { id });
    return () => {
      if (generationRef.current !== generation) return;
      if (read <= shownReadRef.current) return;
      shownReadRef.current = read;
      setConversation(response.aiConversation);
    };
  }, [ikApi]);

  /** Stored messages after the last one shown, page by page. */
  const loadMessages = useCallback(async () => {
    const id = conversationIdRef.current;
    if (!id) return;
    const generation = generationRef.current;
    for (;;) {
      const response = await ikApi.graphqlRequest<{
        aiAssistMessages: AiAssistMessage[];
      }>(AI_ASSIST_MESSAGES_QUERY, {
        conversationId: id,
        afterSeq: lastSeqRef.current,
        limit: PAGE_SIZE,
      });
      if (generationRef.current !== generation) return;
      const loaded = response.aiAssistMessages;
      if (loaded.length > 0) {
        lastSeqRef.current = Math.max(
          lastSeqRef.current,
          loaded[loaded.length - 1].seq,
        );
        setMessages((previous) => mergeMessages(previous, loaded));
      }
      if (loaded.length < PAGE_SIZE) return;
    }
  }, [ikApi]);

  /**
   * The conversation and its new messages. The conversation is read first
   * and shown last: a response then shows as ended (which drops its drafts)
   * only after the messages it stored are shown.
   */
  const load = useCallback(async () => {
    const showConversation = await readConversation();
    await loadMessages();
    showConversation();
  }, [readConversation, loadMessages]);

  const refresh = useCallback(async () => {
    try {
      await load();
    } catch (error) {
      notifyError(error);
    }
  }, [load]);

  // a different conversation: start over
  useEffect(() => {
    conversationIdRef.current = conversationId;
    generationRef.current += 1;
    const generation = generationRef.current;
    setConversation(null);
    setMessages([]);
    setToolStates({});
    setLiveEntities({});
    setStreamLive(false);
    dropLive();
    lastSeqRef.current = 0;
    eventSeqRef.current = {};
    connectedBeforeRef.current = false;
    if (!conversationId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    void refresh().finally(() => {
      if (generationRef.current === generation) setLoading(false);
    });
  }, [conversationId, refresh, dropLive]);

  const handleEvent = useCallback(
    (event: AiAssistStreamEvent) => {
      // A response numbers its events from 1, so a gap means some were lost,
      // e.g. the first ones, sent before this page subscribed. Its drafts may
      // miss text: they are dropped, and come back stored with their step.
      const previousSeq = eventSeqRef.current[event.turnId] ?? 0;
      eventSeqRef.current[event.turnId] = event.seq;
      if (event.seq > previousSeq + 1) {
        dropLive((key) => key.startsWith(`${event.turnId}:`));
        void load().catch(() => {});
      }

      const key = `${event.turnId}:${event.step}:${event.blockIndex}`;
      switch (event.type) {
        case "turn_started":
          void readConversation()
            .then((show) => show())
            .catch(() => {});
          break;
        case "block_start":
          liveKeysRef.current.add(key);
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
          dropLive((draftKey) =>
            draftKey.startsWith(`${event.turnId}:${event.step}:`),
          );
          break;
        case "notice": {
          const noticeKey = `${event.turnId}:${event.step}:notice:${event.seq}`;
          liveKeysRef.current.add(noticeKey);
          setNotices((previous) => [
            ...previous,
            {
              key: noticeKey,
              level: event.level ?? "info",
              text: event.text ?? "",
            },
          ]);
          break;
        }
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
        case "message_saved": {
          // the drafts shown now are the saved step's; they make way for the
          // stored message once it is loaded
          const saved = new Set(liveKeysRef.current);
          const generation = generationRef.current;
          void loadMessages()
            .then(() => {
              if (generationRef.current === generation) {
                dropLive((draftKey) => saved.has(draftKey));
              }
            })
            .catch(() => {});
          break;
        }
        case "turn_finished": {
          const generation = generationRef.current;
          void load()
            .then(() => {
              if (generationRef.current !== generation) return;
              dropLive((draftKey) => draftKey.startsWith(`${event.turnId}:`));
              setToolStates({});
            })
            .catch(() => {});
          break;
        }
      }
    },
    [dropLive, load, loadMessages, readConversation],
  );

  useGraphqlSubscription<AiAssistStreamEvent>({
    ikApi,
    enabled: streaming && !!conversationId,
    query: AI_ASSIST_STREAM_SUBSCRIPTION,
    field: "aiAssistStream",
    variables: { conversationId },
    onData: handleEvent,
    onConnected: () => {
      setStreamLive(true);
      // after a reconnect, events may have been lost: start from what is stored
      if (connectedBeforeRef.current) {
        dropLive();
        void refresh();
      }
      connectedBeforeRef.current = true;
    },
    onClosed: () => setStreamLive(false),
    onError: () => setStreamLive(false),
    onComplete: () => setStreamLive(false),
  });

  const activeTurn = conversation?.activeTurn ?? null;
  const activeTurnId = activeTurn?.id ?? null;

  // nothing runs: what was streamed is stored now, or was lost
  useEffect(() => {
    if (activeTurnId !== null) return;
    dropLive();
    setToolStates({});
  }, [activeTurnId, dropLive]);

  // poll while a response runs; with live updates only to catch lost ones
  const pollMs =
    streaming && streamLive ? LIVE_CHECK_INTERVAL_MS : POLL_INTERVAL_MS;
  useEffect(() => {
    if (!activeTurnId) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const next = () => {
      timer = setTimeout(() => {
        void load()
          .catch(() => {})
          .finally(() => {
            if (!stopped) next();
          });
      }, pollMs);
    };
    next();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [activeTurnId, pollMs, load]);

  const send = useCallback(
    async ({
      text,
      integrationId,
    }: SendArgs): Promise<AiConversation | null> => {
      setSending(true);
      try {
        const response = await ikApi.graphqlRequest<{
          sendAiAssistMessage: SendResult;
        }>(SEND_AI_ASSIST_MESSAGE, {
          input: {
            text,
            conversationId: conversationIdRef.current,
            integrationId: integrationId || null,
          },
        });
        const result = response.sendAiAssistMessage;
        if (conversationIdRef.current === result.conversation.id) {
          // newer than any read sent before it
          shownReadRef.current = conversationReadRef.current;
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
    if (!activeTurnId) return;
    try {
      await ikApi.graphqlRequest(CANCEL_AI_ASSIST_TURN, {
        turnId: activeTurnId,
      });
    } catch (error) {
      notifyError(error);
    }
  }, [ikApi, activeTurnId]);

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
    send,
    cancel,
  };
};
