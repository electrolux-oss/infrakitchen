import { ReactNode, useLayoutEffect, useRef, useState } from "react";

import { HeroExclamationTriangleIcon } from "../../../icons";
import { HeroShareIcon, HeroTagIcon } from "../../../icons";
import { ProviderIcon } from "../../../icons/Icons";
import { Tooltip } from "../../../ui";
import { Label } from "../../../ui/Label";
import { cn } from "../../../utils/cn";
import VersionLifecycleStateChip from "../../VersionLifecycleStateChip";

import { CodeRepository } from "./CodeRepository";
import { entityIcons } from "./entityIcons";
import { EntityLink } from "./EntityLink";
import { UserAvatar } from "./UserAvatar";

export interface EntityRecord {
  /** Unique entity ID, used to build detail links. */
  id?: string;
  /** Display name of the entity. */
  name?: string;
  /** Human-readable identifier, shown as a fallback when no name is set. */
  identifier?: string;
  /** Entity type in snake_case, e.g. ``"source_code"``. */
  entityType?: string;
  /** Wire alias for ``entityType`` — raw entity-data blobs use this name. */
  entityName?: string;
  /** Provider route segment used by integration detail links. */
  integrationProvider?: string;
  /** Source code version (tag or ref). */
  sourceCodeVersion?: string | null;
  /** Git branch of the source code. */
  sourceCodeBranch?: string | null;
  /** Lifecycle state of the entity (e.g. of a template version). */
  lifecycleState?: string | null;
  /** Description of breaking changes introduced by this version. */
  breakingChanges?: string | null;
  /** Template the entity was created from. */
  template?: { name?: string } | null;
  /** Populated for code repositories (``entityType === "source_code"``). */
  /** Repository URL. */
  sourceCodeUrl?: string;
  /** Git hosting provider of the repository. */
  sourceCodeProvider?: string;
  /** Populated for workspaces (``entityType === "workspace"``). */
  workspaceProvider?: string;
  /** IaC tool name of a tool entity (``entityType === "tool"``), when ``name`` holds a display label. */
  tool?: string;
}

export interface EntityProps {
  entity?: EntityRecord | null;
  /** Show the type/template label chip (hidden by default). */
  showLabel?: boolean;
  /** Class name forwarded to the rendered link (or name span when disableLink). */
  linkClassName?: string;
  /** Size of the provider icon shown for integration entities. */
  providerIconSize?: number;
  /** Render the entity name without a navigational link. */
  disableLink?: boolean;
  /** Truncate the link text on a single line (see EntityLink). */
  noWrap?: boolean;
  /** Force the label chip onto its own line below the name, instead of auto-detecting based on available width. */
  stacked?: boolean;
  /** Show the lifecycle chip for Template Version entities when lifecycle data is available. */
  showLifecycleState?: boolean;
  /** Labelled chip, or a compact dot for dense contexts like grid rows. */
  lifecycleVariant?: "chip" | "dot";
  /** Render only the icon/avatar, omitting the name. For dense columns. */
  hideName?: boolean;
}

// ``entityName`` is the entity type in snake_case (and EntityLink's
// routing key), not the display name — title-case it for the tag fallback
// shown when the entity has no template name. Types whose internal name
// differs from their product name get an explicit override.
const ENTITY_TYPE_DISPLAY_NAMES: Record<string, string> = {
  source_code: "Code Repository",
  source_code_version: "Template Version",
  ai_assist: "AI Assist",
  ai_assist_settings: "AI Assist Settings",
  finops_annotation: "FinOps Annotation",
  finops_budget: "FinOps Budget",
  finops_cost_source: "FinOps Cost Source",
};

export function humanizeEntityType(entityName?: string): string {
  if (!entityName) return "";
  if (ENTITY_TYPE_DISPLAY_NAMES[entityName]) {
    return ENTITY_TYPE_DISPLAY_NAMES[entityName];
  }
  return entityName
    .replace(/_/g, " ")
    .split(" ")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export const Entity = ({
  entity,
  showLabel = false,
  linkClassName,
  providerIconSize,
  disableLink = false,
  noWrap = false,
  stacked = false,
  showLifecycleState = true,
  lifecycleVariant = "chip",
  hideName = false,
}: EntityProps) => {
  const isSourceCodeVersion =
    (entity?.entityType || entity?.entityName) === "source_code_version";
  const displayText = isSourceCodeVersion
    ? entity?.sourceCodeVersion ||
      entity?.sourceCodeBranch ||
      entity?.name ||
      entity?.identifier
    : entity?.name || entity?.identifier;
  const rowRef = useRef<HTMLDivElement>(null);
  const [labelWrapped, setLabelWrapped] = useState(false);

  // When the name + label chip don't fit on one line, drop the chip to its own
  // line below the name.
  useLayoutEffect(() => {
    if (!entity || !showLabel || stacked) {
      setLabelWrapped(false);
      return;
    }
    const el = rowRef.current;
    const link = el?.querySelector("a");
    if (!el || !link) return;
    const update = () => {
      const labelEl = el.querySelector(".Entity-typeLabel");
      const labelWidth = labelEl?.getBoundingClientRect().width ?? 0;
      const gapPx = 6; // matches the 0.75 theme spacing between items
      const available = el.clientWidth - labelWidth - gapPx;
      const range = document.createRange();
      range.selectNodeContents(link);
      const textWidth = range.getBoundingClientRect().width;
      range.detach();
      setLabelWrapped(textWidth > available + 1);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, [entity, showLabel, stacked, displayText]);

  if (!entity) {
    return null;
  }
  // Raw entity-data blobs expose the type as `entityName` on the wire;
  // prefer the clearer `entityType` when constructing records directly.
  const entityType = entity.entityType ?? entity.entityName;
  let content: ReactNode;
  let tagLabel: string | undefined;
  if (entityType === "source_code") {
    content = (
      <CodeRepository
        id={entity.id}
        entityName={entityType}
        sourceCodeUrl={entity.sourceCodeUrl ?? entity.name}
        sourceCodeProvider={entity.sourceCodeProvider}
        disableLink={disableLink}
      />
    );
    tagLabel = "Code Repository";
  } else if (entityType === "user") {
    content = (
      <>
        <UserAvatar id={entity.id} identifier={displayText} />
        {/* The avatar links to the user and shows the identifier on hover. */}
        {!hideName &&
          (entity.id ? (
            <EntityLink
              id={entity.id}
              entityName={entityType}
              name={entity.name}
              identifier={entity.identifier}
              className={linkClassName}
              noWrap={noWrap}
            />
          ) : (
            <>{displayText}</>
          ))}
      </>
    );
    tagLabel = "User";
  } else if (entity.id) {
    const SourceCodeRefIcon =
      entityType === "source_code_version"
        ? entity.sourceCodeVersion
          ? HeroTagIcon
          : HeroShareIcon
        : null;
    const entityName = disableLink ? (
      <span className={cn(noWrap && "min-w-0 truncate", linkClassName)}>
        {displayText}
      </span>
    ) : (
      <EntityLink
        id={entity.id}
        entityName={entityType}
        name={displayText}
        identifier={entity.identifier}
        className={linkClassName}
        noWrap={noWrap}
      />
    );

    const showLifecycle =
      entityType === "source_code_version" &&
      showLifecycleState &&
      !!entity.lifecycleState;

    // In the dense "dot" layout, the breaking-changes warning icon is shown
    // separately after the name instead of bundled with the dot, so the
    // order reads as: dot, ref icon, name, warning icon.
    const lifecycleIndicator = showLifecycle && (
      <VersionLifecycleStateChip
        lifecycleState={entity.lifecycleState!}
        breakingChanges={entity.breakingChanges ?? undefined}
        variant={lifecycleVariant}
        hideBreakingChangesWarning={lifecycleVariant === "dot"}
      />
    );
    const hasBreakingChanges = Boolean(entity.breakingChanges?.trim());
    const trailingBreakingChangesWarning = showLifecycle &&
      lifecycleVariant === "dot" &&
      hasBreakingChanges && (
        <Tooltip title={entity.breakingChanges}>
          <HeroExclamationTriangleIcon color="warning" fontSize="small" />
        </Tooltip>
      );

    content = (
      <>
        {/* The dot leads the row; the labelled chip trails the name. */}
        {lifecycleVariant === "dot" && lifecycleIndicator}
        {entityType === "integration" && (
          <ProviderIcon
            provider={entity.integrationProvider}
            size={providerIconSize}
          />
        )}
        {entityType === "tool" && (
          <ProviderIcon
            provider={entity.tool ?? entity.name}
            size={providerIconSize}
          />
        )}
        {entityType === "workspace" && (
          <ProviderIcon
            provider={entity.workspaceProvider}
            size={providerIconSize}
          />
        )}
        {SourceCodeRefIcon && (
          <SourceCodeRefIcon className="shrink-0 text-[18px]" color="action" />
        )}
        {entityName}
        {lifecycleVariant === "dot" && trailingBreakingChangesWarning}
        {lifecycleVariant !== "dot" && lifecycleIndicator}
      </>
    );
    tagLabel = entity.template?.name || humanizeEntityType(entityType);
  } else {
    content = <>{displayText}</>;
    tagLabel = entity.template?.name || humanizeEntityType(entityType);
  }
  const label =
    showLabel && tagLabel ? (
      <Label
        className="Entity-typeLabel"
        size="small"
        label={tagLabel}
        icon={
          entity.template?.name
            ? entityIcons.template
            : entityIcons[entityType ?? ""]
        }
      />
    ) : null;
  const contentRow = "flex min-w-0 items-center gap-1.5";

  if (labelWrapped || stacked) {
    return (
      <div
        className="flex w-full min-w-0 flex-col items-start gap-1"
        ref={rowRef}
      >
        <div className={cn(contentRow, "w-full")}>{content}</div>
        {label}
      </div>
    );
  }

  return (
    <div ref={rowRef} className={contentRow}>
      {content}
      {label}
    </div>
  );
};
