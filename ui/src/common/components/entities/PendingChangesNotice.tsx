import { describePendingKey } from "../../../resources/utils/pendingChanges";
import { Alert, Button } from "../../../ui";

export type PendingChangesContext = "apply" | "plan" | "schedule";

const CONSEQUENCE: Record<PendingChangesContext, string> = {
  apply:
    "Apply uses the last approved configuration: these changes are not applied and stay pending until they are approved or rejected.",
  plan: "This plan uses the last approved configuration and does not include them.",
  schedule:
    "If they are still pending when the apply runs, it uses the last approved configuration without them.",
};

interface PendingChangesNoticeProps {
  /** Keys of the resource's temp state. */
  keys: string[];
  context: PendingChangesContext;
  onReview?: () => void;
}

/** Warns that a resource has changes nobody approved or rejected yet. */
export const PendingChangesNotice = ({
  keys,
  context,
  onReview,
}: PendingChangesNoticeProps) => {
  if (keys.length === 0) return null;
  const fields = [...new Set(keys.map(describePendingKey))].join(", ");

  return (
    <Alert
      severity="warning"
      action={
        onReview && (
          <Button color="inherit" size="small" onClick={onReview}>
            Review
          </Button>
        )
      }
    >
      <strong>
        {keys.length} pending change{keys.length === 1 ? "" : "s"} not yet
        reviewed
      </strong>{" "}
      ({fields}). {CONSEQUENCE[context]}
    </Alert>
  );
};

export default PendingChangesNotice;
