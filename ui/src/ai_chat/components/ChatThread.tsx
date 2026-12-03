import { useEffect, useMemo, useRef } from "react";

import { MarkdownViewer } from "../../common/components/viewers/MarkdownViewer";
import { HeroSparklesIcon } from "../../icons";
import { Alert, Button, Spinner } from "../../ui";
import { LiveNotice, ToolRunState } from "../hooks/useAiChat";
import {
  AiChatMessage,
  AiContentBlock,
  AiDraftBlock,
  AiEntityRef,
  AiToolResultBlock,
} from "../types";

import { ThinkingSummary } from "./ThinkingSummary";
import { ToolCallCard } from "./ToolCallCard";

interface ChatThreadProps {
  messages: AiChatMessage[];
  drafts: AiDraftBlock[];
  notices: LiveNotice[];
  toolStates: Record<string, ToolRunState>;
  liveEntities: Record<string, AiEntityRef[]>;
  responding: boolean;
  /** Older stored messages exist, loaded with `onLoadOlder`. */
  hasOlder?: boolean;
  loadingOlder?: boolean;
  onLoadOlder?: () => void;
}

const noticeSeverity = (level: string) =>
  level === "error" ? "error" : level === "warning" ? "warning" : "info";

const UserBubble = ({ blocks }: { blocks: AiContentBlock[] }) => {
  const text = blocks
    .filter((block) => block.type === "text")
    .map((block) => block.text)
    .join("\n\n");
  if (!text) return null;
  return (
    <div className="flex justify-end">
      <div className="max-w-[80%] rounded-surface bg-selected px-4 py-2 text-body2 whitespace-pre-wrap">
        {text}
      </div>
    </div>
  );
};

const AssistantBlocks = ({
  blocks,
  results,
  toolStates,
  liveEntities,
}: {
  blocks: AiContentBlock[];
  results: Map<string, AiToolResultBlock>;
  toolStates: Record<string, ToolRunState>;
  liveEntities: Record<string, AiEntityRef[]>;
}) => (
  <>
    {blocks.map((block, index) => {
      switch (block.type) {
        case "thinking":
          return (
            <ThinkingSummary
              key={index}
              text={block.text}
              redacted={block.redacted}
            />
          );
        case "text":
          return (
            <MarkdownViewer
              key={index}
              content={block.text}
              internalLinks
              disableInlineCodeCopy
              allowImages={false}
            />
          );
        case "tool_call":
          return (
            <ToolCallCard
              key={block.id}
              name={block.name}
              readOnly={block.read_only}
              input={block.input}
              result={results.get(block.id)}
              runState={toolStates[block.id] ?? "running"}
              liveEntities={liveEntities[block.id]}
            />
          );
        case "notice":
          return (
            <Alert key={index} severity={noticeSeverity(block.level)}>
              {block.text}
            </Alert>
          );
        default:
          return null;
      }
    })}
  </>
);

/** The conversation: stored messages, then what the AI is writing now. */
export const ChatThread = ({
  messages,
  drafts,
  notices,
  toolStates,
  liveEntities,
  responding,
  hasOlder = false,
  loadingOlder = false,
  onLoadOlder,
}: ChatThreadProps) => {
  const endRef = useRef<HTMLDivElement>(null);

  // tool results are shown on the card of the call they answer
  const results = useMemo(() => {
    const map = new Map<string, AiToolResultBlock>();
    for (const message of messages) {
      for (const block of message.content) {
        if (block.type === "tool_result") map.set(block.tool_call_id, block);
      }
    }
    return map;
  }, [messages]);

  // follow new messages, not older ones loaded above
  const lastMessageId = messages[messages.length - 1]?.id;
  const draftLength = drafts.reduce((sum, draft) => sum + draft.text.length, 0);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [lastMessageId, drafts.length, draftLength, responding]);

  return (
    <div className="flex flex-col gap-4">
      {hasOlder && onLoadOlder ? (
        <div className="flex justify-center">
          <Button
            size="small"
            variant="text"
            onClick={onLoadOlder}
            disabled={loadingOlder}
          >
            {loadingOlder ? "Loading…" : "Load earlier messages"}
          </Button>
        </div>
      ) : null}
      {messages.map((message) =>
        message.role === "user" ? (
          <UserBubble key={message.id} blocks={message.content} />
        ) : message.role === "assistant" ? (
          <div key={message.id} className="flex flex-col gap-2">
            <AssistantBlocks
              blocks={message.content}
              results={results}
              toolStates={toolStates}
              liveEntities={liveEntities}
            />
          </div>
        ) : null,
      )}

      {drafts.length > 0 || notices.length > 0 ? (
        <div className="flex flex-col gap-2">
          {notices.map((notice, index) => (
            <Alert key={index} severity={noticeSeverity(notice.level)}>
              {notice.text}
            </Alert>
          ))}
          {drafts.map((draft) =>
            draft.kind === "thinking" ? (
              <ThinkingSummary key={draft.key} text={draft.text} live />
            ) : draft.kind === "tool_call" ? (
              <ToolCallCard
                key={draft.key}
                name={draft.toolName ?? "tool"}
                readOnly={draft.readOnly}
                partialInput={draft.text}
              />
            ) : (
              <MarkdownViewer
                key={draft.key}
                content={draft.text}
                internalLinks
                disableInlineCodeCopy
                allowImages={false}
              />
            ),
          )}
        </div>
      ) : null}

      {responding && drafts.length === 0 ? (
        <div className="flex items-center gap-2 text-body2 text-fg-muted [&_svg]:size-4">
          <HeroSparklesIcon />
          <span>Working</span>
          <Spinner size={14} />
        </div>
      ) : null}
      <div ref={endRef} />
    </div>
  );
};
