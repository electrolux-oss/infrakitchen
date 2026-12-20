import { useState } from "react";

import { deleteIconButtonClass } from "../../common/components/buttons/deleteIconButtonClass";
import { CommonDialog } from "../../common/components/dialogs/CommonDialog";
import { RelativeTime } from "../../common/components/fields/RelativeTime";
import {
  HeroChevronDownIcon,
  HeroChevronLeftIcon,
  HeroPlusCircleIcon,
  HeroTrashIcon,
} from "../../icons";
import { Button, IconButton, Spinner, Tooltip } from "../../ui";
import { cn } from "../../utils/cn";
import { AiConversation } from "../types";

interface ConversationListProps {
  conversations: AiConversation[];
  selectedId: string | null;
  loading: boolean;
  onSelect: (conversationId: string) => void;
  onNew: () => void;
  newDisabled?: boolean;
  onDelete: (conversation: AiConversation) => Promise<void>;
  onHide: () => void;
}

export const ConversationList = ({
  conversations,
  selectedId,
  loading,
  onSelect,
  onNew,
  newDisabled = false,
  onDelete,
  onHide,
}: ConversationListProps) => {
  const [toDelete, setToDelete] = useState<AiConversation | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [recentsOpen, setRecentsOpen] = useState(true);
  const empty = !loading && conversations.length === 0;

  return (
    <div className="flex h-full min-h-0 flex-col gap-2 rounded-surface border border-divider bg-paper p-2">
      <div className="flex items-center gap-1">
        <Button
          variant="text"
          className="min-w-0 flex-1 justify-start text-fg"
          startIcon={<HeroPlusCircleIcon />}
          disabled={newDisabled}
          onClick={onNew}
        >
          New chat
        </Button>
        <Tooltip title="Hide chats">
          <IconButton
            size="small"
            className="text-fg-muted"
            aria-label="Hide chats"
            onClick={onHide}
          >
            <HeroChevronLeftIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </div>
      {empty ? null : (
        <button
          type="button"
          className="flex h-9 w-full shrink-0 cursor-pointer items-center gap-1 rounded-md border-0 bg-transparent px-3 text-left hover:bg-hover"
          aria-expanded={recentsOpen}
          onClick={() => setRecentsOpen((open) => !open)}
        >
          <HeroChevronDownIcon
            fontSize="small"
            className={cn(
              "text-fg-muted transition-transform",
              !recentsOpen && "-rotate-90",
            )}
          />
          <span className="text-caption font-medium text-fg-muted uppercase">
            Recents
          </span>
        </button>
      )}
      <nav
        className={cn(
          "min-h-0 flex-1 overflow-y-auto",
          !recentsOpen && "hidden",
        )}
        aria-label="Conversations"
      >
        {loading && conversations.length === 0 ? (
          <div className="flex justify-center p-4">
            <Spinner size={18} />
          </div>
        ) : null}
        {empty ? (
          <p className="m-0 px-3 py-2 text-body2 text-fg-muted">
            Your chats will appear here.
          </p>
        ) : null}
        <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
          {conversations.map((conversation) => (
            <li key={conversation.id} className="group relative">
              <button
                type="button"
                onClick={() => onSelect(conversation.id)}
                className={cn(
                  "flex w-full cursor-pointer flex-col gap-0.5 rounded-surface border-0 bg-transparent px-3 py-2 pr-9 text-left text-fg hover:bg-hover",
                  conversation.id === selectedId && "bg-selected",
                )}
                aria-current={
                  conversation.id === selectedId ? "page" : undefined
                }
              >
                <span className="truncate text-body2 font-medium">
                  {conversation.title || "Untitled chat"}
                </span>
                <span className="flex items-center gap-1.5 text-caption text-fg-muted">
                  {conversation.activeTurn ? <Spinner size={10} /> : null}
                  <RelativeTime date={conversation.updatedAt} />
                </span>
              </button>
              <Tooltip title="Delete">
                <IconButton
                  size="small"
                  aria-label={`Delete ${conversation.title || "chat"}`}
                  className={cn(
                    deleteIconButtonClass,
                    "absolute top-2 right-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100",
                  )}
                  onClick={() => setToDelete(conversation)}
                >
                  <HeroTrashIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </li>
          ))}
        </ul>
      </nav>
      <CommonDialog
        open={toDelete !== null}
        title="Delete conversation"
        maxWidth="xs"
        fullWidth
        onClose={() => {
          if (!deleting) setToDelete(null);
        }}
        content={
          <p className="m-0 text-body2">
            Delete &quot;{toDelete?.title || "Untitled chat"}&quot;? A response
            in progress is stopped. This cannot be undone.
          </p>
        }
        actions={
          <Button
            variant="contained"
            color="error"
            loading={deleting}
            onClick={async () => {
              if (!toDelete) return;
              setDeleting(true);
              try {
                await onDelete(toDelete);
              } finally {
                setDeleting(false);
                setToDelete(null);
              }
            }}
          >
            Delete
          </Button>
        }
      />
    </div>
  );
};
