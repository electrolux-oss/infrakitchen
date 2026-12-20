import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useLocation, useNavigate, useParams } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { useFillViewportHeight } from "../../common/hooks/useFillViewportHeight";
import { notifyError } from "../../common/hooks/useNotification";
import PageContainer from "../../common/PageContainer";
import { HeroChevronRightIcon, HeroSparklesIcon } from "../../icons";
import { IconButton, Spinner, Tooltip } from "../../ui";
import { cn } from "../../utils/cn";
import { ChatComposer } from "../components/ChatComposer";
import { ChatThread } from "../components/ChatThread";
import { ConversationList } from "../components/ConversationList";
import { NoAiIntegrationState } from "../components/NoAiIntegrationState";
import { AiAssistLocationState } from "../components/OpenAiAssistButton";
import { TurnFooter } from "../components/TurnFooter";
import { AI_CONVERSATIONS_QUERY, DELETE_AI_CONVERSATION } from "../graphql";
import { useAiAssist } from "../hooks/useAiAssist";
import { useAiIntegrations } from "../hooks/useAiIntegrations";
import { useFollowScrollEnd } from "../hooks/useFollowScrollEnd";
import { AiConversation } from "../types";

const LIST_OPEN_STORAGE_KEY = "ai-assist-conversation-list-open";

const SUGGESTIONS = [
  "Which resources failed or are waiting for approval?",
  "Summarize the templates we have and what they create.",
  "Show the resource tree of my most recently updated resource.",
];

export const AiAssistPage = () => {
  const { conversation_id: conversationId = null } = useParams();
  const { ikApi, linkPrefix } = useConfig();
  const navigate = useNavigate();
  const { ref: fillRef, height } = useFillViewportHeight({
    bottomOffset: 24,
    minHeight: 420,
  });

  const { integrations, loading: integrationsLoading } = useAiIntegrations();
  const chat = useAiAssist(conversationId);

  const [listOpen, setListOpen] = useState(
    () => localStorage.getItem(LIST_OPEN_STORAGE_KEY) !== "false",
  );
  const toggleList = useCallback(() => {
    setListOpen((open) => {
      localStorage.setItem(LIST_OPEN_STORAGE_KEY, String(!open));
      return !open;
    });
  }, []);

  const [conversations, setConversations] = useState<AiConversation[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  // "Open chat" on an integration preselects it
  const location = useLocation();
  const requestedIntegrationId =
    (location.state as AiAssistLocationState | null)?.integration_id ?? "";
  const [pickedIntegrationId, setPickedIntegrationId] = useState<string>(
    requestedIntegrationId,
  );
  useEffect(() => {
    if (requestedIntegrationId) setPickedIntegrationId(requestedIntegrationId);
  }, [requestedIntegrationId]);

  const loadConversations = useCallback(async () => {
    try {
      const response = await ikApi.graphqlRequest<{
        aiConversations: AiConversation[];
      }>(AI_CONVERSATIONS_QUERY, { offset: 0, limit: 100 });
      setConversations(response.aiConversations);
    } catch (error) {
      notifyError(error);
    } finally {
      setConversationsLoading(false);
    }
  }, [ikApi]);

  // reload the list when a response starts or ends (titles, order, spinners)
  const activeTurnId = chat.activeTurn?.id ?? null;
  useEffect(() => {
    void loadConversations();
  }, [loadConversations, activeTurnId]);

  const integrationId = useMemo(() => {
    const available = new Set(
      integrations.map((integration) => integration.id),
    );
    if (pickedIntegrationId && available.has(pickedIntegrationId))
      return pickedIntegrationId;
    const current = chat.conversation?.integrationId;
    if (current && available.has(current)) return current;
    return integrations[0]?.id ?? "";
  }, [integrations, pickedIntegrationId, chat.conversation?.integrationId]);

  const openConversation = useCallback(
    (id: string | null) => {
      setPickedIntegrationId("");
      navigate(`${linkPrefix}ai-assist${id ? `/${id}` : ""}`);
    },
    [navigate, linkPrefix],
  );

  const composerRef = useRef<HTMLElement>(null);
  const startNewChat = useCallback(() => {
    openConversation(null);
    composerRef.current?.querySelector("textarea")?.focus();
  }, [openConversation]);

  const { send } = chat;
  const handleSend = useCallback(
    async (text: string): Promise<boolean> => {
      const conversation = await send({ text, integrationId });
      if (!conversation) return false;
      // the list reloads when the response starts (see above)
      if (conversation.id !== conversationId) openConversation(conversation.id);
      return true;
    },
    [send, integrationId, conversationId, openConversation],
  );

  const lastUserText = useMemo(() => {
    for (let i = chat.messages.length - 1; i >= 0; i--) {
      const message = chat.messages[i];
      if (message.role !== "user") continue;
      const block = message.content.find((item) => item.type === "text");
      if (block?.type === "text") return block.text;
    }
    return null;
  }, [chat.messages]);

  const handleDelete = useCallback(
    async (conversation: AiConversation) => {
      try {
        await ikApi.graphqlRequest(DELETE_AI_CONVERSATION, {
          id: conversation.id,
        });
        if (conversation.id === conversationId) openConversation(null);
        await loadConversations();
      } catch (error) {
        notifyError(error);
      }
    },
    [ikApi, conversationId, openConversation, loadConversations],
  );

  const responding = !!chat.activeTurn;
  const latestTurn = chat.conversation?.latestTurn ?? null;

  // follow the answer as it streams, unless the user scrolled up to read;
  // older messages loaded above are not followed
  const { ref: threadRef, scrollToEnd } = useFollowScrollEnd();
  const lastMessage = chat.messages[chat.messages.length - 1];
  const draftLength = chat.drafts.reduce(
    (sum, draft) => sum + draft.text.length,
    0,
  );
  const followedRef = useRef<{
    conversationId: string | null;
    lastMessageId?: string;
  }>({ conversationId: null });
  useEffect(() => {
    const previous = followedRef.current;
    // another conversation opened, or the user just sent a message: go to the
    // end whatever they scrolled to
    const force =
      previous.conversationId !== conversationId ||
      (lastMessage?.role === "user" &&
        lastMessage.id !== previous.lastMessageId);
    followedRef.current = { conversationId, lastMessageId: lastMessage?.id };
    scrollToEnd(force);
  }, [
    conversationId,
    lastMessage?.id,
    lastMessage?.role,
    chat.drafts.length,
    chat.notices.length,
    draftLength,
    responding,
    chat.loading,
    scrollToEnd,
  ]);
  const showEmptyIntegrations =
    !integrationsLoading && integrations.length === 0;
  const noIntegrationState = showEmptyIntegrations && !conversationId;
  // nothing to list or chat with until an AI integration exists
  const showList =
    !(showEmptyIntegrations && !conversationsLoading) ||
    conversations.length > 0;

  return (
    <PageContainer
      title="AI Assist"
      icon={<HeroSparklesIcon />}
      description="Ask about your infrastructure or have the AI make changes. It uses InfraKitchen with your permissions."
    >
      <div
        ref={fillRef}
        style={{ height }}
        className={cn(
          "grid min-h-0 w-full grid-cols-1 gap-4",
          !showList
            ? "md:grid-cols-1"
            : listOpen
              ? "md:grid-cols-[16rem_minmax(0,1fr)]"
              : "md:grid-cols-[auto_minmax(0,1fr)]",
        )}
      >
        <aside className={cn("hidden min-h-0", showList && "md:block")}>
          {listOpen ? (
            <ConversationList
              onHide={toggleList}
              conversations={conversations}
              selectedId={conversationId}
              loading={conversationsLoading}
              onSelect={openConversation}
              onNew={startNewChat}
              newDisabled={showEmptyIntegrations}
              onDelete={handleDelete}
            />
          ) : (
            <Tooltip title="Show chats">
              <IconButton
                className="border border-divider bg-paper hover:bg-hover"
                size="small"
                aria-label="Show chats"
                onClick={toggleList}
              >
                <HeroChevronRightIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          )}
        </aside>

        <section
          ref={composerRef}
          className={cn(
            "flex min-h-0 flex-col",
            !noIntegrationState &&
              "rounded-surface border border-divider bg-paper",
          )}
        >
          {noIntegrationState ? (
            <NoAiIntegrationState />
          ) : (
            <>
              <div
                ref={threadRef}
                className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6"
              >
                {chat.loading ? (
                  <div className="flex justify-center p-8">
                    <Spinner />
                  </div>
                ) : conversationId ? (
                  <div className="mx-auto flex max-w-4xl flex-col gap-4">
                    <ChatThread
                      messages={chat.messages}
                      drafts={chat.drafts}
                      notices={chat.notices}
                      toolStates={chat.toolStates}
                      liveEntities={chat.liveEntities}
                      responding={responding}
                    />
                    {!responding && latestTurn ? (
                      <TurnFooter
                        turn={latestTurn}
                        retrying={chat.sending}
                        onRetry={
                          lastUserText
                            ? () => void handleSend(lastUserText)
                            : undefined
                        }
                      />
                    ) : null}
                  </div>
                ) : (
                  <div className="mx-auto flex max-w-2xl flex-col items-center gap-4 py-10 text-center">
                    <HeroSparklesIcon className="size-8 text-fg-muted" />
                    <h2 className="m-0 text-h6">What do you want to know?</h2>
                    <div className="flex flex-col gap-2">
                      {SUGGESTIONS.map((suggestion) => (
                        <button
                          key={suggestion}
                          type="button"
                          disabled={!integrationId || chat.sending}
                          className="cursor-pointer rounded-surface border border-divider bg-transparent px-4 py-2 text-body2 text-fg hover:bg-hover disabled:cursor-default disabled:opacity-60"
                          onClick={() => void handleSend(suggestion)}
                        >
                          {suggestion}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
              <div className="border-t border-divider px-4 py-3 sm:px-6">
                {!chat.streaming && responding ? (
                  <div className="mb-2 text-caption text-fg-muted">
                    Live updates are off; the response appears step by step.
                  </div>
                ) : null}
                <ChatComposer
                  integrations={integrations}
                  integrationId={integrationId}
                  onIntegrationChange={setPickedIntegrationId}
                  responding={responding}
                  sending={chat.sending}
                  onSend={handleSend}
                  onStop={() => void chat.cancel()}
                />
              </div>
            </>
          )}
        </section>
      </div>
    </PageContainer>
  );
};
