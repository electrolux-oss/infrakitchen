import React from "react";

import { useEntityProvider } from "../../common";
import { ActionButton } from "../../common/components/buttons/ActionButton";
import { DiffViewer } from "../../common/components/code/DiffViewer";
import { CommonDialog } from "../../common/components/dialogs/CommonDialog";
import { IkEntity } from "../../types";
import { Spinner } from "../../ui";
import { ENTITY_ACTION, ENTITY_STATUS } from "../../utils/constants";
import { GqlResourceTempState } from "../graphql";
import { describeNewResource, pickCurrentState } from "../utils/pendingState";

export interface ResourceStateReviewDialogProps {
  open: boolean;
  onClose: () => void;
  actions?: string[];
  entity?: IkEntity;
  entity_id: string;
  title?: string;
  entity_name?: string;
  resourceTempState?: GqlResourceTempState | null;
  loading?: boolean;
  error?: unknown;
}

export const ResourceStateReviewDialog: React.FC<
  ResourceStateReviewDialogProps
> = ({
  open,
  onClose,
  entity,
  actions,
  title = "State Difference",
  resourceTempState = null,
  loading = false,
  error,
}) => {
  const { refreshEntity } = useEntityProvider();
  const currentRevision = entity?.revision_number ?? entity?.revisionNumber;

  const stringify = (value: unknown) => JSON.stringify(value, null, 2);
  // A resource that was never applied has no temp state; show its configuration as all new.
  const isNewResource =
    !resourceTempState &&
    !loading &&
    !error &&
    !!entity &&
    entity.status !== ENTITY_STATUS.APPROVAL_PENDING;
  const diff = resourceTempState
    ? {
        originalTitle:
          currentRevision != null ? `v${currentRevision}` : "Current",
        modifiedTitle: "Pending changes",
        originalText: stringify(
          pickCurrentState(entity, resourceTempState.value),
        ),
        modifiedText: stringify(resourceTempState.value),
      }
    : isNewResource
      ? {
          originalTitle: "Not created",
          modifiedTitle: "New resource",
          originalText: "",
          modifiedText: stringify(describeNewResource(entity)),
        }
      : null;

  return (
    <CommonDialog
      title={title}
      maxWidth={entity?.status === ENTITY_STATUS.APPROVAL_PENDING ? "sm" : "xl"}
      open={open}
      onClose={onClose}
      content={
        <>
          {error && (
            <p className="m-0 text-body2 text-error">
              Error loading resource state:{" "}
              {String((error as Error)?.message || error)}
            </p>
          )}
          {loading && !resourceTempState && (
            <div className="flex justify-center py-8">
              <Spinner />
            </div>
          )}
          {diff && (
            <div className="w-full">
              <div className="rounded-surface border border-divider bg-paper p-0 text-fg">
                <div className="max-h-[70vh] w-full max-w-full overflow-auto">
                  <DiffViewer splitView={!isNewResource} {...diff} />
                </div>
              </div>
            </div>
          )}
          {entity?.status === ENTITY_STATUS.APPROVAL_PENDING && (
            <p className="m-0 text-body2 text-warning">
              Resource is pending approval.
            </p>
          )}
        </>
      }
      actions={
        <>
          {actions?.includes(ENTITY_ACTION.APPROVE) && (
            <>
              <ActionButton
                action={ENTITY_ACTION.APPROVE}
                onSubmit={() => {
                  onClose();
                  refreshEntity?.();
                }}
                variant="contained"
              >
                Approve
              </ActionButton>
              <ActionButton
                action={ENTITY_ACTION.REJECT}
                onSubmit={() => {
                  onClose();
                  refreshEntity?.();
                }}
                color="error"
                variant="contained"
              >
                Reject
              </ActionButton>
            </>
          )}
        </>
      }
    />
  );
};

export default ResourceStateReviewDialog;
