import { createElement, useMemo, useState } from "react";

import { useConfig } from "../../context/ConfigContext";
import { humanizeEntityType } from "../entities/Entity";
import { entityIcons } from "../entities/entityIcons";
import { entityPath } from "../entities/entityPath";
import { RelativeTime } from "../fields/RelativeTime";

import { notifyEntityDeleted } from "./entityDeletedEvents";
import {
  EntityPreviewContext,
  EntityPreviewContextValue,
  EntityTimestamps,
} from "./EntityPreviewContext";
import { EntityPreviewErrorBoundary } from "./EntityPreviewErrorBoundary";
import { EntityPreviewPanel } from "./EntityPreviewPanel";
import { useEntityPreviewPage } from "./EntityPreviewSlot";

export interface EntityPreviewProps {
  /** snake_case entity type, e.g. `source_code_version`. */
  type: string;
  id: string;
  /** Should keep one identity (it is part of the panel's context value). */
  onClose: () => void;
}

/**
 * An entity's detail page in the right-hand preview panel. The picked tab is
 * kept while switching between entities; deleting the entity closes the panel
 * and refreshes the lists showing it.
 */
export const EntityPreview = ({ type, id, onClose }: EntityPreviewProps) => {
  const { linkPrefix } = useConfig();
  const Page = useEntityPreviewPage()(type);
  const [tab, setTab] = useState<string>();
  const [timestamps, setTimestamps] = useState<EntityTimestamps>();

  const contextValue = useMemo<EntityPreviewContextValue>(
    () => ({
      entityId: id,
      tab,
      setTab,
      onDeleted: () => {
        onClose();
        notifyEntityDeleted(type, id);
      },
      setTimestamps,
    }),
    [tab, onClose, type, id],
  );

  if (!Page) return null;

  const entityLabel = humanizeEntityType(type);

  return (
    <EntityPreviewContext.Provider value={contextValue}>
      <EntityPreviewPanel
        entityLabel={entityLabel}
        entityIcon={entityIcons[type]}
        fullPageHref={entityPath(linkPrefix, type, id, tab)}
        meta={<TimestampsLabel timestamps={timestamps} />}
        onClose={onClose}
      >
        {/* Keyed so switching entities starts a fresh view (and clears an
            error). `Page` is the route's module-level lazy component, not
            one made during render. */}
        <EntityPreviewErrorBoundary
          key={`${type}:${id}`}
          entityLabel={entityLabel}
        >
          {createElement(Page)}
        </EntityPreviewErrorBoundary>
      </EntityPreviewPanel>
    </EntityPreviewContext.Provider>
  );
};

/** "Created 3 days ago · updated just now", or nothing until loaded. */
const TimestampsLabel = ({
  timestamps,
}: {
  timestamps: EntityTimestamps | undefined;
}) => {
  const { createdAt, updatedAt } = timestamps ?? {};
  if (!createdAt && !updatedAt) return null;
  return (
    <>
      {createdAt && (
        <>
          Created <RelativeTime date={createdAt} className="text-caption" />
        </>
      )}
      {createdAt && updatedAt && " · "}
      {updatedAt && (
        <>
          {createdAt ? "updated" : "Updated"}{" "}
          <RelativeTime date={updatedAt} className="text-caption" />
        </>
      )}
    </>
  );
};
