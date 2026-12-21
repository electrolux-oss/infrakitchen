import { useMemo, useState } from "react";

import {
  PermissionWrapper,
  UserAvatar,
  useConfig,
  useHasPermission,
} from "../../common";
import { deleteIconButtonClass } from "../../common/components/buttons/deleteIconButtonClass";
import { CommonDialog } from "../../common/components/dialogs";
import { RelativeTime } from "../../common/components/fields/RelativeTime";
import { notify, notifyError } from "../../common/hooks/useNotification";
import {
  HeroPencilSquareIcon,
  HeroPlusCircleIcon,
  HeroTrashIcon,
} from "../../icons";
import {
  Button,
  DataTable,
  type DataTableColumn,
  IconButton,
  type SortModel,
  Tooltip,
} from "../../ui";
import { formatPeriod } from "../constants";
import { DELETE_ANNOTATION_MUTATION } from "../graphql";
import { useCostAnnotations } from "../hooks/useCostAnnotations";
import { CostAnnotation } from "../types";

import { AnnotationDialog } from "./AnnotationDialog";

export function Annotations() {
  const { ikApi } = useConfig();
  const { annotations, reload } = useCostAnnotations();
  const canEdit = useHasPermission("api:cost", "read");
  const [sortModel, setSortModel] = useState<SortModel>([
    { field: "date", sort: "desc" },
  ]);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<CostAnnotation | null>(null);
  const [deleting, setDeleting] = useState<CostAnnotation | null>(null);

  const columns = useMemo<DataTableColumn<CostAnnotation>[]>(() => {
    const base: DataTableColumn<CostAnnotation>[] = [
      {
        field: "date",
        headerName: "Date",
        width: 140,
        valueGetter: (_, row) => row.annotationDate,
        renderCell: ({ row }) => (
          <span className="whitespace-nowrap">
            {formatPeriod(row.annotationDate, false, true)}
          </span>
        ),
      },
      {
        field: "title",
        headerName: "Title",
        flex: 1,
        minWidth: 180,
        sortable: false,
      },
      {
        field: "description",
        headerName: "Description",
        flex: 2,
        minWidth: 240,
        sortable: false,
        renderCell: ({ row }) => (
          <span className="whitespace-pre-wrap text-fg-muted">
            {row.description || "—"}
          </span>
        ),
      },
      {
        field: "createdAt",
        headerName: "Created",
        width: 140,
        valueGetter: (_, row) => row.createdAt ?? "",
        renderCell: ({ row }) => (
          <div className="inline-flex min-w-0 items-center gap-1.5">
            {row.createdAt ? (
              <RelativeTime date={row.createdAt} compact />
            ) : null}
            {row.creator?.identifier && (
              <UserAvatar
                id={row.creator.id}
                identifier={row.creator.identifier}
              />
            )}
          </div>
        ),
      },
    ];
    if (!canEdit) return base;
    return [
      ...base,
      {
        field: "actions",
        headerName: "",
        width: 100,
        sortable: false,
        resizable: false,
        hideable: false,
        align: "right",
        renderCell: ({ row }) => (
          <div className="flex justify-end gap-1">
            <Tooltip title="Edit">
              <IconButton
                size="small"
                aria-label="Edit"
                onClick={() => {
                  setEditing(row);
                  setDialogOpen(true);
                }}
              >
                <HeroPencilSquareIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            <Tooltip title="Delete">
              <IconButton
                size="small"
                className={deleteIconButtonClass}
                aria-label="Delete"
                onClick={() => setDeleting(row)}
              >
                <HeroTrashIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </div>
        ),
      },
    ];
  }, [canEdit]);

  const remove = async () => {
    if (!deleting) return;
    try {
      await ikApi.graphqlRequest(DELETE_ANNOTATION_MUTATION, {
        id: deleting.id,
      });
      notify("Annotation deleted", "success");
      setDeleting(null);
      await reload();
    } catch (error) {
      notifyError(error);
    }
  };

  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <p className="m-0 text-body2 text-fg-muted">
          Notes on dates, like a cost optimization that has been done. They can
          be shown on the cost graph of the Overview tab.
        </p>
        <PermissionWrapper
          requiredPermission="api:cost"
          permissionAction="read"
        >
          <Button
            variant="contained"
            startIcon={<HeroPlusCircleIcon />}
            onClick={() => {
              setEditing(null);
              setDialogOpen(true);
            }}
          >
            New annotation
          </Button>
        </PermissionWrapper>
      </div>

      <div className="min-w-0 overflow-hidden rounded-surface border border-divider bg-paper">
        <DataTable
          rows={annotations}
          columns={columns}
          sortModel={sortModel}
          onSortModelChange={setSortModel}
          emptyLabel="No annotations yet."
          hideFooter={annotations.length <= 10}
          aria-label="Cost annotations"
        />
      </div>

      <AnnotationDialog
        open={dialogOpen}
        annotation={editing}
        onClose={() => setDialogOpen(false)}
        onSaved={() => {
          setDialogOpen(false);
          void reload();
        }}
      />

      <CommonDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete annotation?"
        content={
          <p className="m-0 text-body2">
            This permanently deletes the annotation{" "}
            <strong>{deleting?.title}</strong>. Your cost data is not affected.
          </p>
        }
        actions={
          <Button variant="contained" color="error" onClick={remove}>
            Delete
          </Button>
        }
      />
    </div>
  );
}
