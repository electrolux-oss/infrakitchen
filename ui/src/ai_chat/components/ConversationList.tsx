import { useState } from "react";

import { CommonDialog } from "../../common/components/dialogs/CommonDialog";
import { RelativeTime } from "../../common/components/fields/RelativeTime";
import { HeroPlusCircleIcon, HeroTrashIcon } from "../../icons";
import { Button, IconButton, Spinner, Tooltip } from "../../ui";
import { cn } from "../../utils/cn";
import { AiConversation } from "../types";

interface ConversationListProps {
  conversations: AiConversation[];
  selectedId: string | null;
  loading: boolean;
  onSelect: (conversationId: string) => void;
  onNew: () => void;
  onDelete: (conversation: AiConversation) => Promise<void>;
}

export const ConversationList = ({
  conversations,
  selectedId,
  loading,
  onSelect,
  onNew,
  onDelete,
}: ConversationListProps) => {
  const [toDelete, setToDelete] = useState<AiConversation | null>(null);
  const [deleting, setDeleting] = useState(false);

  return (
    <div className="flex h-full min-h-0 flex-col gap-2">
      <Button
        fullWidth
        startIcon={<HeroPlusCircleIcon />}
        onClick={onNew}
        disabled={selectedId === null}
      >
        New chat
      </Button>
      <nav
        className="min-h-0 flex-1 overflow-y-auto"
        aria-label="Conversations"
      >
        {loading && conversations.length === 0 ? (
          <div className="flex justify-center p-4">
            <Spinner size={18} />
          </div>
        ) : null}
        {!loading && conversations.length === 0 ? (
          <p className="m-0 p-2 text-caption text-fg-muted">
            No conversations yet.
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
                  className="absolute top-2 right-1 border-0 bg-transparent opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [&_svg]:size-4"
                  onClick={() => setToDelete(conversation)}
                >
                  <HeroTrashIcon />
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
          <>
            <Button onClick={() => setToDelete(null)} disabled={deleting}>
              Cancel
            </Button>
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
          </>
        }
      />
    </div>
  );
};
