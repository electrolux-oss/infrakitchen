import { useCallback, useEffect, useMemo, useState } from "react";

import { useLocation, useNavigate, useParams } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { useFillViewportHeight } from "../../common/hooks/useFillViewportHeight";
import { notifyError } from "../../common/hooks/useNotification";
import PageContainer from "../../common/PageContainer";
import { HeroSparklesIcon } from "../../icons";
import { Spinner } from "../../ui";
import { ChatComposer } from "../components/ChatComposer";
import { ChatThread } from "../components/ChatThread";
import { ConversationList } from "../components/ConversationList";
import { NoAiIntegrationState } from "../components/NoAiIntegrationState";
import { AiChatLocationState } from "../components/OpenAiChatButton";
import { TurnFooter } from "../components/TurnFooter";
import { AI_CONVERSATIONS_QUERY, DELETE_AI_CONVERSATION } from "../graphql";
import { useAiChat } from "../hooks/useAiChat";
import { useAiIntegrations } from "../hooks/useAiIntegrations";
import { useAiModels } from "../hooks/useAiModels";
import { AiConversation } from "../types";

const SUGGESTIONS = [
  "Which resources failed or are waiting for approval?",
  "Summarize the templates we have and what they create.",
  "Show the resource tree of my most recently updated resource.",
];

export const AiChatPage = () => {
  const { conversation_id: conversationId = null } = useParams();
  const { ikApi, linkPrefix } = useConfig();
  const navigate = useNavigate();
  const { ref: fillRef, height } = useFillViewportHeight({
    bottomOffset: 24,
    minHeight: 420,
  });

  const { integrations, loading: integrationsLoading } = useAiIntegrations();
  const chat = useAiChat(conversationId);

  const [conversations, setConversations] = useState<AiConversation[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  // "Open chat" on an integration preselects it
  const location = useLocation();
  const requestedIntegrationId =
    (location.state as AiChatLocationState | null)?.integration_id ?? "";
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
  }, [loadConversations, activeTurnId, conversationId]);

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

  const {
    models,
    loading: modelsLoading,
    error: modelsError,
  } = useAiModels(integrationId);
  // null: not picked here, so the conversation keeps its model
  const [pickedModel, setPickedModel] = useState<string | null>(null);
  useEffect(() => {
    setPickedModel(null);
  }, [conversationId, integrationId]);
  // another integration's model would not work with this one
  const conversationModel =
    chat.conversation?.integrationId === integrationId
      ? (chat.conversation?.model ?? "")
      : "";
  const model = pickedModel ?? conversationModel;

  const openConversation = useCallback(
    (id: string | null) => {
      setPickedIntegrationId("");
      navigate(`${linkPrefix}ai-chat${id ? `/${id}` : ""}`);
    },
    [navigate, linkPrefix],
  );

  const handleSend = useCallback(
    async (text: string): Promise<boolean> => {
      // null keeps the conversation's model; the server resets it when the
      // integration changes
      const conversation = await chat.send({
        text,
        integrationId,
        model: pickedModel,
      });
      if (!conversation) return false;
      if (conversation.id !== conversationId) openConversation(conversation.id);
      void loadConversations();
      return true;
    },
    [
      chat,
      integrationId,
      pickedModel,
      conversationId,
      openConversation,
      loadConversations,
    ],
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
  const showEmptyIntegrations =
    !integrationsLoading && integrations.length === 0;

  return (
    <PageContainer
      title="AI Chat"
      icon={<HeroSparklesIcon />}
      description="Ask about your infrastructure or have the AI make changes. It uses InfraKitchen with your permissions."
    >
      <div
        ref={fillRef}
        style={{ height }}
        className="grid min-h-0 grid-cols-1 gap-4 md:grid-cols-[16rem_minmax(0,1fr)]"
      >
        <aside className="hidden min-h-0 md:block">
          <ConversationList
            conversations={conversations}
            selectedId={conversationId}
            loading={conversationsLoading}
            onSelect={openConversation}
            onNew={() => openConversation(null)}
            onDelete={handleDelete}
          />
        </aside>

        <section className="flex min-h-0 flex-col rounded-surface border border-divider bg-paper">
          {showEmptyIntegrations && !conversationId ? (
            <NoAiIntegrationState />
          ) : (
            <>
              <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6">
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
                      hasOlder={chat.hasOlder}
                      loadingOlder={chat.loadingOlder}
                      onLoadOlder={() => void chat.loadOlder()}
                    />
                    {!responding && latestTurn ? (
                      <TurnFooter
                        turn={latestTurn}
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
                  models={models}
                  modelsLoading={modelsLoading}
                  modelsError={modelsError}
                  model={model}
                  onModelChange={setPickedModel}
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
