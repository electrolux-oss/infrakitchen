import { useEntityProvider } from "../../common/context/EntityContext";
import { HeroClockIcon } from "../../icons";
import { Alert, Button } from "../../ui";
import { ENTITY_ACTION } from "../../utils";

import ResourceStateReviewDialog from "./ResourceStateReviewDialog";

export const ResourceReviewView = () => {
  // Open state lives in the context so Plan/Apply confirmations can open the review
  const {
    entity,
    actions,
    reviewOpen: openStateReview,
    setReviewOpen: setOpenStateReview,
  } = useEntityProvider();
  const hasCheckStateDifferencePermission =
    actions.includes(ENTITY_ACTION.APPROVE) ||
    actions.includes(ENTITY_ACTION.HAS_TEMPORARY_STATE);

  return (
    <>
      {hasCheckStateDifferencePermission && (
        <Alert
          severity="warning"
          icon={<HeroClockIcon fontSize="inherit" />}
          className="items-center py-1 [&>div]:py-0 [&>span]:py-0"
          action={
            <Button
              color="inherit"
              size="small"
              onClick={() => setOpenStateReview(true)}
            >
              Review
            </Button>
          }
        >
          {actions.includes(ENTITY_ACTION.APPROVE)
            ? "This resource has pending changes awaiting your approval."
            : "This resource has pending changes awaiting owner approval."}
        </Alert>
      )}
      <ResourceStateReviewDialog
        open={openStateReview}
        entity={entity as any}
        entity_id={entity.id}
        actions={actions}
        title="Review Changes"
        entity_name={entity.entityName}
        resourceTempState={entity.tempState}
        onClose={() => {
          setOpenStateReview(false);
        }}
      />
    </>
  );
};
