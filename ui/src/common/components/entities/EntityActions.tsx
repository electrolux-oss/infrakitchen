import { useState } from "react";

import { useNavigate } from "react-router";

import {
  HeroArrowPathRoundedSquareIcon,
  HeroArrowUturnRightIcon,
  HeroClipboardDocumentIcon,
  HeroClipboardDocumentListIcon,
  HeroPencilSquareIcon,
  HeroPlayCircleIcon,
} from "../../../icons";
import { Badge, Button, Tooltip } from "../../../ui";
import { ENTITY_ACTION } from "../../../utils/constants";
import { useConfig } from "../../context/ConfigContext";
import { useEntityProvider } from "../../context/EntityContext";
import { buildEntityActionMutation } from "../../graphql/entityActionMutation";
import { notify, notifyError } from "../../hooks/useNotification";
import { ActionButton } from "../buttons/ActionButton";
import { CommonDialog } from "../dialogs/CommonDialog";

import { entityPath } from "./entityPath";
import { PendingChangesNotice } from "./PendingChangesNotice";

export interface EntityActionsProps {
  entity_name: string;
  entity_id: string;
  showEditAction?: boolean;
}
export function EntityActions(props: EntityActionsProps) {
  const { entity_id, entity_name, showEditAction } = props;

  const { ikApi, linkPrefix } = useConfig();
  const {
    actions,
    refreshActions,
    refreshEntity,
    entity,
    pendingChanges,
    setReviewOpen,
  } = useEntityProvider();
  const navigate = useNavigate();
  const [enabling, setEnabling] = useState(false);
  // Plan and Apply run the approved configuration; only the temp-state plan includes these
  const pendingKeys = Object.keys(pendingChanges ?? {});
  const hasPending = pendingKeys.length > 0;
  const canPlanPending =
    hasPending && actions.includes(ENTITY_ACTION.DRYRUN_WITH_TEMP_STATE);
  const pendingCountText = `${pendingKeys.length} pending change${pendingKeys.length === 1 ? "" : "s"}`;

  const [dialogValues, setDialogValues] = useState<{
    [key: string]: boolean;
  }>({
    approval: false,
    execute: false,
    sync: false,
    recreate: false,
    retry: false,
    dryrun: false,
    dryrun_with_temp_state: false,
  });

  const handleEnable = async () => {
    setEnabling(true);
    try {
      await ikApi.graphqlRequest(buildEntityActionMutation(entity_name), {
        id: entity_id,
        input: { action: ENTITY_ACTION.ENABLE },
      });
      notify("Entity enabled", "success");
      // Refresh actions and the entity so header/status buttons flip (a
      // disabled entity becomes enabled).
      if (refreshActions) refreshActions();
      if (refreshEntity) refreshEntity();
    } catch (error) {
      notifyError(error);
    } finally {
      setEnabling(false);
    }
  };

  const changeDialog = async (dialog: string) => {
    setDialogValues((dialogValues) => {
      return { ...dialogValues, [dialog]: !dialogValues[dialog] as boolean };
    });
  };

  const changeDialogWithRefresh = async (dialog: string) => {
    changeDialog(dialog);
    // Actions drive which header buttons show (e.g. Enable for a disabled
    // entity), so refresh both the action list and the entity itself — only
    // refreshing actions leaves entity.status stale.
    if (refreshActions) refreshActions();
    if (refreshEntity) refreshEntity();
  };

  const reviewInsteadOf = (dialog: string) => {
    changeDialog(dialog);
    setReviewOpen(true);
  };

  return (
    <>
      {actions.includes("dryrun") && !entity?.abstract && (
        <Tooltip
          title={
            hasPending
              ? `Preview the last approved configuration, without the ${pendingCountText}`
              : "Preview what will change before applying"
          }
        >
          <Button
            onClick={() => changeDialog("dryrun")}
            startIcon={<HeroClipboardDocumentListIcon />}
          >
            Plan
          </Button>
        </Tooltip>
      )}
      {actions.includes("dryrun") &&
        !entity?.abstract &&
        actions.includes("has_temporary_state") && (
          <Tooltip title="Preview what approving the pending changes would change">
            <Button
              onClick={() => changeDialog("dryrun_with_temp_state")}
              startIcon={<HeroClipboardDocumentIcon />}
            >
              Plan with pending changes
            </Button>
          </Tooltip>
        )}
      {actions.includes("execute") && !entity?.abstract && (
        <Badge
          color="warning"
          badgeContent={hasPending ? pendingKeys.length : undefined}
        >
          <Tooltip
            title={
              hasPending
                ? `Applies the last approved configuration, without the ${pendingCountText}`
                : "Apply changes to infrastructure"
            }
          >
            <Button
              onClick={() => changeDialog("execute")}
              startIcon={<HeroPlayCircleIcon />}
            >
              Apply
            </Button>
          </Tooltip>
        </Badge>
      )}
      {actions.includes("retry") && (
        <Button onClick={() => changeDialog("retry")}>Retry</Button>
      )}

      {actions.includes("sync") && (
        <Button
          onClick={() => changeDialog("sync")}
          startIcon={<HeroArrowPathRoundedSquareIcon />}
        >
          Sync
        </Button>
      )}

      {actions.includes("recreate") && (
        <Button
          onClick={() => changeDialog("recreate")}
          startIcon={<HeroArrowUturnRightIcon />}
        >
          Recreate
        </Button>
      )}
      {actions.includes("enable") && (
        <Button onClick={() => void handleEnable()} disabled={enabling}>
          {enabling ? "Enabling..." : "Enable"}
        </Button>
      )}
      {actions.includes("edit") && showEditAction && (
        <Tooltip title="Edit configuration">
          <Button
            className="min-w-0 px-2"
            onClick={() =>
              navigate(entityPath(linkPrefix, entity_name, entity_id, "edit"))
            }
          >
            <HeroPencilSquareIcon />
          </Button>
        </Tooltip>
      )}
      <CommonDialog
        title="Confirmation"
        content={
          hasPending ? (
            <div className="flex flex-col gap-3">
              <PendingChangesNotice keys={pendingKeys} context="apply" />
              <p className="m-0 text-body2">
                Review the pending changes first, or apply the last approved
                configuration without them.
              </p>
            </div>
          ) : (
            "This will apply the changes. Do you want to continue?"
          )
        }
        maxWidth={hasPending ? "sm" : "xs"}
        actions={
          <>
            <ActionButton
              action={ENTITY_ACTION.EXECUTE}
              onSubmit={() => changeDialog("execute")}
              color="error"
              variant={hasPending ? "outlined" : "contained"}
            >
              {hasPending ? "Apply without pending changes" : "Apply"}
            </ActionButton>
            {hasPending && (
              <Button
                variant="contained"
                onClick={() => reviewInsteadOf("execute")}
              >
                Review changes
              </Button>
            )}
          </>
        }
        open={dialogValues.execute}
        onClose={() => changeDialog("execute")}
      />

      <CommonDialog
        title="Request Retry"
        content="Do you want to execute it again?"
        maxWidth="xs"
        actions={
          <ActionButton
            action={ENTITY_ACTION.RETRY}
            onSubmit={() => changeDialog("retry")}
            color="error"
            variant="contained"
          >
            Retry
          </ActionButton>
        }
        open={dialogValues.retry}
        onClose={() => changeDialog("retry")}
      />

      <CommonDialog
        title="Sync Repository"
        content="This will synchronize repository tags and branches. Do you want to continue?"
        maxWidth="xs"
        actions={
          <ActionButton
            action={ENTITY_ACTION.SYNC}
            onSubmit={() => changeDialog("sync")}
          >
            Sync
          </ActionButton>
        }
        open={dialogValues.sync}
        onClose={() => changeDialog("sync")}
      />

      <CommonDialog
        title="Confirmation"
        content={
          hasPending ? (
            <div className="flex flex-col gap-3">
              <PendingChangesNotice
                keys={pendingKeys}
                context="plan"
                onReview={() => reviewInsteadOf("dryrun")}
              />
              <p className="m-0 text-body2">
                This will create an execution plan to preview the changes.
              </p>
            </div>
          ) : (
            "This will create an execution plan to preview the changes. Do you want to continue?"
          )
        }
        maxWidth={hasPending ? "sm" : "xs"}
        actions={
          <>
            <ActionButton
              action={ENTITY_ACTION.DRYRUN}
              onSubmit={() => changeDialog("dryrun")}
            >
              {hasPending ? "Plan without pending changes" : "Plan"}
            </ActionButton>
            {canPlanPending && (
              <ActionButton
                action={ENTITY_ACTION.DRYRUN_WITH_TEMP_STATE}
                onSubmit={() => changeDialog("dryrun")}
                variant="contained"
              >
                Plan with pending changes
              </ActionButton>
            )}
          </>
        }
        open={dialogValues.dryrun}
        onClose={() => changeDialog("dryrun")}
      />
      <CommonDialog
        title="Confirmation"
        content="This will create an execution plan that includes the pending changes, so you can see what approving them would change. Nothing is applied. Do you want to continue?"
        maxWidth="xs"
        actions={
          <ActionButton
            action={ENTITY_ACTION.DRYRUN_WITH_TEMP_STATE}
            onSubmit={() => changeDialog("dryrun_with_temp_state")}
          >
            Plan with pending changes
          </ActionButton>
        }
        open={dialogValues.dryrun_with_temp_state}
        onClose={() => changeDialog("dryrun_with_temp_state")}
      />

      <CommonDialog
        title="Request recreate"
        content="Recreate will return entity back. Do you want to approve the request?"
        maxWidth="xs"
        actions={
          <ActionButton
            action={ENTITY_ACTION.RECREATE}
            onSubmit={() => changeDialogWithRefresh("recreate")}
          >
            Recreate
          </ActionButton>
        }
        open={dialogValues.recreate}
        onClose={() => changeDialog("recreate")}
      />
    </>
  );
}

export default EntityActions;
