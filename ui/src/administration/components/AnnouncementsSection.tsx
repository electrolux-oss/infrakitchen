import { useEffect, useState } from "react";

import { useConfig } from "../../common";
import {
  ANNOUNCEMENT_COLORS,
  getAnnouncementColor,
} from "../../common/announcementColors";
import { deleteIconButtonClass } from "../../common/components/buttons/deleteIconButtonClass";
import { BaseCard } from "../../common/components/cards/BaseCard";
import { CommonDialog } from "../../common/components/dialogs";
import type { Announcement } from "../../common/context/ConfigContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroPencilSquareIcon, HeroTrashIcon } from "../../icons";
import {
  Button,
  Card,
  CardContent,
  FormControlLabel,
  IconButton,
  Label,
  MenuItem,
  Switch,
  TextField,
  Tooltip,
} from "../../ui";
import { cn } from "../../utils/cn";
import {
  ANNOUNCEMENTS_QUERY,
  CREATE_ANNOUNCEMENT_MUTATION,
  DELETE_ANNOUNCEMENT_MUTATION,
  UPDATE_ANNOUNCEMENT_MUTATION,
} from "../graphql";

// the same limit as the server
const MAX_MESSAGE_LENGTH = 500;

interface AnnouncementDraft {
  // null while creating a new announcement
  id: string | null;
  message: string;
  color: string;
  enabled: boolean;
}

const NEW_ANNOUNCEMENT: AnnouncementDraft = {
  id: null,
  message: "",
  color: "blue",
  enabled: true,
};

const ColorSwatch = ({ color }: { color: string }) => (
  <span className="flex items-center gap-2">
    <span
      aria-hidden
      className={cn(
        "size-3 shrink-0 rounded-full border-2",
        getAnnouncementColor(color).swatch,
      )}
    />
    {getAnnouncementColor(color).label}
  </span>
);

export const AnnouncementsSection = () => {
  const { ikApi, setAnnouncements: setShownAnnouncements } = useConfig();
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState<AnnouncementDraft | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const result = await ikApi.graphqlRequest<{
          announcements: Announcement[];
        }>(ANNOUNCEMENTS_QUERY);
        setAnnouncements(result.announcements);
      } catch (error: any) {
        notifyError(error);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [ikApi]);

  // Apply the change from the mutation result instead of fetching again: the server commits after
  // it answers, so a fetch right away can still see the old rows. The banners of every page follow.
  const apply = (next: Announcement[]) => {
    setAnnouncements(next);
    setShownAnnouncements?.(next);
  };

  const save = async (announcement: AnnouncementDraft) => {
    const input = {
      message: announcement.message.trim(),
      color: announcement.color,
      enabled: announcement.enabled,
    };
    try {
      setSaving(true);
      if (announcement.id) {
        const result = await ikApi.graphqlRequest<{
          updateAnnouncement: Announcement;
        }>(UPDATE_ANNOUNCEMENT_MUTATION, { id: announcement.id, input });
        apply(
          announcements.map((existing) =>
            existing.id === result.updateAnnouncement.id
              ? result.updateAnnouncement
              : existing,
          ),
        );
      } else {
        const result = await ikApi.graphqlRequest<{
          createAnnouncement: Announcement;
        }>(CREATE_ANNOUNCEMENT_MUTATION, { input });
        // newest first, like the server's list
        apply([result.createAnnouncement, ...announcements]);
      }
      return true;
    } catch (error: any) {
      notifyError(error);
      return false;
    } finally {
      setSaving(false);
    }
  };

  const handleSaveDraft = async () => {
    if (draft && (await save(draft))) {
      notify(
        draft.id ? "Announcement updated" : "Announcement created",
        "success",
      );
      setDraft(null);
    }
  };

  const handleDelete = async () => {
    if (!deleteId) return;
    try {
      setSaving(true);
      await ikApi.graphqlRequest(DELETE_ANNOUNCEMENT_MUTATION, {
        id: deleteId,
      });
      apply(
        announcements.filter((announcement) => announcement.id !== deleteId),
      );
      notify("Announcement deleted", "success");
      setDeleteId(null);
    } catch (error: any) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  const draftMessage = draft?.message.trim() ?? "";
  const draftValid =
    draftMessage.length > 0 && draftMessage.length <= MAX_MESSAGE_LENGTH;

  return (
    <>
      <BaseCard
        name="Announcements"
        description="Banners at the top of every page for all users, for example planned maintenance. Users can close one, and it comes back when it is edited."
        className="mt-8"
        actions={
          <Button
            variant="contained"
            size="medium"
            disabled={loading}
            onClick={() => setDraft(NEW_ANNOUNCEMENT)}
          >
            Add announcement
          </Button>
        }
      >
        <div className="col-span-full flex flex-col gap-3">
          {announcements.map((announcement) => (
            <Card key={announcement.id} variant="outlined">
              <CardContent className="flex items-start gap-3 p-3 last:pb-3">
                <span
                  aria-hidden
                  className={cn(
                    "mt-1.5 size-3 shrink-0 rounded-full border-2",
                    getAnnouncementColor(announcement.color).swatch,
                  )}
                />
                <div className="flex min-w-0 flex-1 flex-col gap-1">
                  <p
                    className={cn(
                      "m-0 text-body2 [word-break:break-word] whitespace-pre-line",
                      !announcement.enabled && "text-fg-muted",
                    )}
                  >
                    {announcement.message}
                  </p>
                  {!announcement.enabled ? (
                    <div>
                      <Label label="Hidden" size="small" />
                    </div>
                  ) : null}
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <Tooltip
                    title={
                      announcement.enabled ? "Hide from users" : "Show to users"
                    }
                  >
                    <Switch
                      size="small"
                      checked={announcement.enabled}
                      disabled={saving}
                      onChange={(_event, checked) =>
                        save({ ...announcement, enabled: checked })
                      }
                      inputProps={{
                        "aria-label": "Show this announcement to users",
                      }}
                    />
                  </Tooltip>
                  <Tooltip title="Edit announcement">
                    <IconButton
                      size="small"
                      aria-label="Edit announcement"
                      disabled={saving}
                      onClick={() => setDraft({ ...announcement })}
                    >
                      <HeroPencilSquareIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                  <Tooltip title="Delete announcement">
                    <IconButton
                      size="small"
                      aria-label="Delete announcement"
                      className={deleteIconButtonClass}
                      disabled={saving}
                      onClick={() => setDeleteId(announcement.id)}
                    >
                      <HeroTrashIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </div>
              </CardContent>
            </Card>
          ))}
          {!loading && announcements.length === 0 ? (
            <p className="m-0 text-body2 text-fg-muted">No announcements.</p>
          ) : null}
        </div>
      </BaseCard>

      <CommonDialog
        open={draft !== null}
        onClose={() => setDraft(null)}
        title={draft?.id ? "Edit announcement" : "Add announcement"}
        content={
          draft ? (
            <div className="flex flex-col gap-4">
              <TextField
                label="Message"
                value={draft.message}
                multiline
                minRows={2}
                autoFocus
                error={draftMessage.length > MAX_MESSAGE_LENGTH}
                helperText={
                  draftMessage.length > MAX_MESSAGE_LENGTH
                    ? `Use at most ${MAX_MESSAGE_LENGTH} characters.`
                    : `${draftMessage.length}/${MAX_MESSAGE_LENGTH}`
                }
                onChange={(event) =>
                  setDraft({ ...draft, message: event.target.value })
                }
              />
              <TextField
                select
                label="Color"
                value={draft.color}
                onChange={(event) =>
                  setDraft({ ...draft, color: event.target.value })
                }
                selectProps={{
                  renderValue: (value) => (
                    <ColorSwatch color={value as string} />
                  ),
                }}
              >
                {ANNOUNCEMENT_COLORS.map((color) => (
                  <MenuItem key={color.value} value={color.value}>
                    <ColorSwatch color={color.value} />
                  </MenuItem>
                ))}
              </TextField>
              <FormControlLabel
                className="-ml-[3.5px]"
                control={
                  <Switch
                    checked={draft.enabled}
                    onChange={(_event, checked) =>
                      setDraft({ ...draft, enabled: checked })
                    }
                  />
                }
                label="Show to users"
              />
            </div>
          ) : null
        }
        actions={
          <Button
            variant="contained"
            disabled={saving || !draftValid}
            onClick={handleSaveDraft}
          >
            Save
          </Button>
        }
      />

      <CommonDialog
        open={deleteId !== null}
        onClose={() => setDeleteId(null)}
        maxWidth="xs"
        title="Delete announcement?"
        content="Are you sure you want to delete this announcement? It disappears for every user, and this action cannot be undone."
        actions={
          <Button
            color="error"
            variant="contained"
            onClick={handleDelete}
            disabled={saving}
          >
            Delete
          </Button>
        }
      />
    </>
  );
};
