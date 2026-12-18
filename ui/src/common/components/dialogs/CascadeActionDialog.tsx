import React, { useEffect, useState } from "react";

import {
  HeroArrowTopRightOnSquareIcon,
  HeroExclamationTriangleIcon,
  HeroInformationCircleIcon,
} from "../../../icons";
import {
  GqlResourceCascadeNode,
  GqlResourceTreeNode,
  RESOURCE_CASCADE_PREVIEW_QUERY,
  RESOURCE_TREE_QUERY,
} from "../../../resources/graphql";
import {
  Alert,
  Spinner,
  Button,
  Checkbox,
  IconButton,
  Label,
  Tooltip,
} from "../../../ui";
import { cn } from "../../../utils/cn";
import { useConfig } from "../../context";
import { getStateColor, paletteBgClass } from "../../utils";
import { entityPath } from "../entities/entityPath";
import { ConfirmNameField } from "../fields/ConfirmNameField";
import { StatusLabel } from "../labels";

import { CommonDialog } from "./CommonDialog";

export type CascadeMode = "destroy" | "plan" | "apply" | "blueprint";

const MODE_TEXT: Record<
  CascadeMode,
  { verb: string; button: string; busy: string }
> = {
  destroy: {
    verb: "destroyed",
    button: "Cascade Destroy",
    busy: "Destroying…",
  },
  plan: { verb: "planned", button: "Cascade Plan", busy: "Creating…" },
  apply: { verb: "applied", button: "Cascade Apply", busy: "Creating…" },
  blueprint: {
    verb: "included",
    button: "Create Blueprint",
    busy: "Opening…",
  },
};

/** Modes that ask the server which resources will run. */
const PREVIEW_MODES: CascadeMode[] = ["plan", "apply"];

interface CascadeActionDialogProps {
  mode: CascadeMode;
  open: boolean;
  onClose: () => void;
  entityId: string;
  entityName: string;
  /**
   * Receives the resources the user deselected (always empty for destroy) and
   * the selected resources, parents first.
   */
  onConfirm: (excludeIds: string[], resources: SelectedResource[]) => void;
  loading: boolean;
}

const DESELECTED = "deselected";

function flattenTree(node: GqlResourceTreeNode): GqlResourceTreeNode[] {
  return [node, ...(node.children ?? []).flatMap(flattenTree)];
}

export interface SelectedResource {
  id: string;
  templateId: string;
  /** Resources above it in the tree, on any path */
  ancestorIds: string[];
}

interface TreeEntry {
  templateId: string;
  /** Resources above it in the tree, on any path */
  ancestors: Set<string>;
}

/** Each resource of the tree once, in tree order. */
function treeEntries(tree: GqlResourceTreeNode | null): Map<string, TreeEntry> {
  const byId = new Map<string, TreeEntry>();
  const walk = (node: GqlResourceTreeNode, ancestors: string[]) => {
    const entry = byId.get(node.id) ?? {
      templateId: node.templateId,
      ancestors: new Set<string>(),
    };
    ancestors.forEach((id) => entry.ancestors.add(id));
    byId.set(node.id, entry);
    for (const child of node.children ?? []) {
      walk(child, [...ancestors, node.id]);
    }
  };
  if (tree) walk(tree, []);
  return byId;
}

/** The selected resources, each once, in tree (parent-first) order. */
function selectedResources(
  entries: Map<string, TreeEntry>,
  excluded: Set<string>,
): SelectedResource[] {
  return [...entries]
    .filter(([id]) => !excluded.has(id))
    .map(([id, { templateId, ancestors }]) => ({
      id,
      templateId,
      ancestorIds: [...ancestors],
    }));
}

/**
 * Toggles a resource of a blueprint selection and keeps the tree whole: an
 * unticked resource takes the resources below it out with it, and a ticked
 * one brings back the resources above and below it. A resource stays out
 * while any resource above it is out, such as a child with another parent
 * that is still unticked.
 */
function toggleSubtree(
  entries: Map<string, TreeEntry>,
  excluded: Set<string>,
  resourceId: string,
  selected: boolean,
): Set<string> {
  const below = [...entries]
    .filter(([, { ancestors }]) => ancestors.has(resourceId))
    .map(([id]) => id);
  const above = selected ? [...(entries.get(resourceId)?.ancestors ?? [])] : [];
  const next = new Set(excluded);
  for (const id of [resourceId, ...below, ...above]) {
    if (selected) next.delete(id);
    else next.add(id);
  }
  return new Set(
    [...entries]
      .filter(
        ([id, { ancestors }]) =>
          next.has(id) || [...ancestors].some((a) => next.has(a)),
      )
      .map(([id]) => id),
  );
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

interface RowSelection {
  skipped: Map<string, string | null>;
  /** Included resources with unreviewed changes. */
  pending: Set<string>;
  pendingHint: string;
  /** Undefined for destroy, which always covers the whole tree. */
  onToggle?: (resourceId: string, selected: boolean) => void;
}

const ResourceRow = ({
  resource,
  depth,
  selection,
}: {
  resource: GqlResourceTreeNode;
  depth: number;
  selection: RowSelection;
}) => {
  const { linkPrefix } = useConfig();
  const colors = getStateColor(resource.status, resource.state);
  const skipReason = selection.skipped.get(resource.id);
  const deselected = skipReason === DESELECTED;
  // Only resources the cascade would run, or that the user deselected, can be toggled
  const selectable = skipReason === undefined || deselected;

  return (
    <div
      className="flex items-center gap-3 rounded-surface px-2 py-1.5 hover:bg-hover"
      style={{ paddingLeft: (1 + depth * 2) * 8 }}
    >
      {selection.onToggle && (
        <Checkbox
          size="small"
          className="m-0 shrink-0"
          checked={skipReason === undefined}
          disabled={!selectable}
          aria-label={`Include ${resource.name}`}
          onChange={(event) =>
            selection.onToggle?.(resource.id, event.target.checked)
          }
        />
      )}
      <Tooltip title={resource.status} arrow>
        <span
          className={cn(
            "block h-2 w-2 shrink-0 rounded-full",
            paletteBgClass(colors.borderColor),
          )}
        />
      </Tooltip>
      {/* name + template */}
      <div className={cn("min-w-0 flex-1", skipReason && "opacity-60")}>
        <p className="m-0 overflow-hidden text-body2 leading-[1.2] font-medium text-ellipsis whitespace-nowrap">
          {resource.name}
        </p>
        {resource.templateName && (
          <span className="text-caption leading-[1.2] text-fg-muted">
            {resource.templateName}
          </span>
        )}
      </div>
      {skipReason && !deselected && (
        <Tooltip title="This resource will be skipped" arrow>
          <Label size="small" tone="warning" label={`Skipped: ${skipReason}`} />
        </Tooltip>
      )}
      {!skipReason && selection.pending.has(resource.id) && (
        <Tooltip title={selection.pendingHint} arrow>
          <Label size="small" tone="warning" label="Pending changes" />
        </Tooltip>
      )}
      <StatusLabel status={resource.status} state={resource.state} compact />
      <Tooltip title="Open in new tab" arrow>
        <IconButton
          className="shrink-0 text-fg-muted"
          size="small"
          href={entityPath(linkPrefix, "resource", resource.id)}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Open ${resource.name}`}
          onClick={(e) => e.stopPropagation()}
        >
          <HeroArrowTopRightOnSquareIcon className="text-[14px]" />
        </IconButton>
      </Tooltip>
    </div>
  );
};

function renderTreeRows(
  node: GqlResourceTreeNode,
  selection: RowSelection,
  depth = 0,
  path = "",
): React.ReactElement[] {
  // A resource with several parents appears once per path
  const key = `${path}/${node.id}`;
  return [
    <ResourceRow
      key={key}
      resource={node}
      depth={depth}
      selection={selection}
    />,
    ...(node.children ?? []).flatMap((child) =>
      renderTreeRows(child, selection, depth + 1, key),
    ),
  ];
}

/**
 * Confirmation dialog for an action on a resource and every resource that
 * depends on it. Plan and apply ask the server which resources will run, so
 * skipped ones are shown with the reason, and let the user deselect
 * resources; the preview is refreshed after every change.
 */
export const CascadeActionDialog = ({
  mode,
  open,
  onClose,
  entityId,
  entityName,
  onConfirm,
  loading,
}: CascadeActionDialogProps) => {
  const { ikApi } = useConfig();
  const [confirmValue, setConfirmValue] = useState("");
  const [tree, setTree] = useState<GqlResourceTreeNode | null>(null);
  const [treeLoading, setTreeLoading] = useState(false);
  const [preview, setPreview] = useState<GqlResourceCascadeNode[] | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [excluded, setExcluded] = useState<Set<string>>(() => new Set());
  const excludeIds = [...excluded].sort();
  const excludeKey = excludeIds.join(",");

  useEffect(() => {
    if (!open) {
      setConfirmValue("");
      setTree(null);
      setPreview(null);
      setPreviewError(null);
      setExcluded(new Set());
      return;
    }
    setTreeLoading(true);
    ikApi
      .graphqlRequest<{ resourceTree: GqlResourceTreeNode | null }>(
        RESOURCE_TREE_QUERY,
        { id: entityId, direction: "children" },
      )
      .then((response) => setTree(response.resourceTree ?? null))
      .catch(() => setTree(null))
      .finally(() => setTreeLoading(false));
  }, [open, entityId, ikApi]);

  useEffect(() => {
    if (!open || !PREVIEW_MODES.includes(mode)) return;
    let stale = false;
    setPreviewLoading(true);
    ikApi
      .graphqlRequest<{
        resourceCascadePreview: GqlResourceCascadeNode[];
      }>(RESOURCE_CASCADE_PREVIEW_QUERY, {
        id: entityId,
        action: mode,
        excludeIds: excludeKey ? excludeKey.split(",") : [],
      })
      .then((response) => {
        if (stale) return;
        setPreview(response.resourceCascadePreview);
        setPreviewError(null);
      })
      .catch((error: unknown) => {
        if (stale) return;
        setPreview(null);
        setPreviewError(errorMessage(error));
      })
      .finally(() => {
        if (!stale) setPreviewLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [open, entityId, ikApi, mode, excludeKey]);

  const entries = treeEntries(tree);

  const toggle = (resourceId: string, selected: boolean) =>
    setExcluded((current) => {
      if (mode === "blueprint") {
        return toggleSubtree(entries, current, resourceId, selected);
      }
      // Plan and apply can run children without their parent
      const next = new Set(current);
      if (selected) next.delete(resourceId);
      else next.add(resourceId);
      return next;
    });

  const text = MODE_TEXT[mode];
  const skipped = new Map<string, string | null>(
    (preview ?? [])
      .filter((node) => !node.included)
      .map((node) => [node.resourceId, node.reason]),
  );
  // Keep deselections visible while the preview reloads or after it fails
  for (const id of excluded) skipped.set(id, DESELECTED);
  const pending = new Set(
    (preview ?? [])
      .filter((node) => node.included && node.pendingChanges)
      .map((node) => node.resourceId),
  );
  const selection: RowSelection = {
    skipped,
    pending,
    pendingHint:
      mode === "apply"
        ? "Not reviewed yet: the last approved configuration is applied and the changes stay pending"
        : "Not reviewed yet: the plan uses the last approved configuration",
    onToggle: mode === "destroy" ? undefined : toggle,
  };
  const resources = selectedResources(entries, excluded);
  const count =
    mode === "destroy"
      ? (tree ? flattenTree(tree) : []).length
      : mode === "blueprint"
        ? resources.length
        : (preview ?? []).filter((node) => node.included).length;

  const canConfirm =
    mode === "destroy"
      ? confirmValue === entityName
      : mode === "blueprint"
        ? !treeLoading && count > 0
        : !treeLoading && !previewLoading && !previewError && count > 0;

  const heading = `${count} resource${count === 1 ? "" : "s"} will be ${text.verb}`;

  return (
    <CommonDialog
      maxWidth="sm"
      resizable
      open={open}
      onClose={onClose}
      title="Confirmation"
      content={
        <div className="flex min-h-0 flex-1 flex-col gap-4">
          {mode === "destroy" && (
            <Alert severity="error" icon={<HeroExclamationTriangleIcon />}>
              This will permanently destroy <strong>{entityName}</strong> and
              every resource that depends on it. This cannot be undone.
            </Alert>
          )}
          {mode === "plan" && (
            <Alert severity="info" icon={<HeroInformationCircleIcon />}>
              Plans <strong>{entityName}</strong> and every resource that
              depends on it, parents first. Nothing is changed. Untick resources
              to skip them.
            </Alert>
          )}
          {mode === "apply" && (
            <Alert severity="warning" icon={<HeroExclamationTriangleIcon />}>
              Applies <strong>{entityName}</strong> and every resource that
              depends on it, parents first. Resources waiting for approval are
              skipped. Nothing is approved automatically. Untick resources to
              skip them.
            </Alert>
          )}

          {mode === "blueprint" && (
            <Alert severity="info" icon={<HeroInformationCircleIcon />}>
              Creates a blueprint from the templates of{" "}
              <strong>{entityName}</strong> and the resources that depend on it.
              Each resource adds its own copy of its template. Untick a resource
              to leave it out together with the resources that depend on it;
              ticking a resource also ticks the resources it depends on.
            </Alert>
          )}

          {previewError && <Alert severity="error">{previewError}</Alert>}

          {pending.size > 0 && (
            <Alert severity="warning" icon={<HeroExclamationTriangleIcon />}>
              {pending.size} resource{pending.size === 1 ? " has" : "s have"}{" "}
              pending changes not yet reviewed.{" "}
              {mode === "apply"
                ? "Their last approved configuration is applied; the pending changes are not applied and stay pending until approved or rejected."
                : "The plan uses their last approved configuration and does not include the pending changes."}{" "}
              Review them first, or untick those resources to skip them.
            </Alert>
          )}

          <div className="flex min-h-0 flex-1 flex-col">
            <h6 className="m-0 mb-1 text-subtitle2 text-grey-500">
              {treeLoading ? "Loading affected resources…" : heading}
            </h6>

            {/* Capped until the user resizes the dialog (inline height), then fills it */}
            <div className="max-h-65 min-h-20 overflow-hidden overflow-y-auto rounded-surface border border-divider [[style*='height']_&]:max-h-none [[style*='height']_&]:flex-1">
              {treeLoading ? (
                <div className="flex items-center justify-center gap-3 py-6">
                  <Spinner size={16} />
                  <p className="m-0 text-body2 text-fg-muted">
                    Fetching dependency tree…
                  </p>
                </div>
              ) : tree ? (
                renderTreeRows(tree, selection)
              ) : (
                <p className="m-0 p-4 text-body2 text-fg-muted">
                  Could not load resource tree.
                </p>
              )}
            </div>
          </div>

          {mode === "destroy" && (
            <ConfirmNameField
              name={entityName}
              value={confirmValue}
              onChange={setConfirmValue}
            />
          )}
        </div>
      }
      actions={
        <Button
          variant="contained"
          color={mode === "plan" || mode === "blueprint" ? "primary" : "error"}
          disabled={loading || !canConfirm}
          onClick={() =>
            onConfirm(mode === "destroy" ? [] : excludeIds, resources)
          }
        >
          {loading ? text.busy : text.button}
        </Button>
      }
    />
  );
};

type ModeDialogProps = Omit<CascadeActionDialogProps, "mode">;

export const CascadeDestroyDialog = (props: ModeDialogProps) => (
  <CascadeActionDialog mode="destroy" {...props} />
);
