import { useState } from "react";

import { InlineCode } from "../../common/components/code/InlineCode";
import { CommonDialog } from "../../common/components/dialogs/CommonDialog";
import { ConfirmNameField } from "../../common/components/fields/ConfirmNameField";
import { useConfig } from "../../common/context";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroExclamationTriangleIcon } from "../../icons";
import { Alert, Button } from "../../ui";
import {
  GqlUser,
  REMOVE_USER_ACCESS_MUTATION,
  UserAccessRemoval,
} from "../graphql";

const CATEGORY_LABELS: Record<string, string> = {
  policies: "role and policy assignments",
  project_owners: "project ownerships",
  service_owners: "service ownerships",
  subscriptions: "notification subscriptions",
  personal_access_tokens: "personal access tokens",
};

const summarize = (result: UserAccessRemoval) => {
  const parts = result.removed
    .filter((item) => item.count > 0)
    .map(
      (item) =>
        `${item.count} ${CATEGORY_LABELS[item.category] ?? item.category}`,
    );
  return parts.length > 0
    ? `Access removed: ${parts.join(", ")}`
    : "Access removed: nothing was left to remove";
};

interface RemoveUserAccessDialogProps {
  user: GqlUser;
  open: boolean;
  onClose: () => void;
  onRemoved: () => void;
}

export const RemoveUserAccessDialog = ({
  user,
  open,
  onClose,
  onRemoved,
}: RemoveUserAccessDialogProps) => {
  const { ikApi } = useConfig();
  const [confirm, setConfirm] = useState("");
  const [loading, setLoading] = useState(false);

  const linkedAccounts = [
    ...(user.primaryAccount ?? []),
    ...(user.secondaryAccounts ?? []),
  ];

  const close = () => {
    setConfirm("");
    onClose();
  };

  const removeAccess = () => {
    setLoading(true);
    ikApi
      .graphqlRequest<{ removeUserAccess: UserAccessRemoval }>(
        REMOVE_USER_ACCESS_MUTATION,
        { id: user.id },
      )
      .then((response) => {
        notify(summarize(response.removeUserAccess), "success");
        close();
        onRemoved();
      })
      .catch(notifyError)
      .finally(() => setLoading(false));
  };

  return (
    <CommonDialog
      maxWidth="sm"
      title="Confirmation"
      open={open}
      onClose={close}
      content={
        <div className="flex flex-col gap-4">
          <Alert severity="error" icon={<HeroExclamationTriangleIcon />}>
            <div className="flex flex-col gap-2">
              <span>
                This removes every role and policy assignment, project and
                service ownership, notification subscription and personal access
                token of <InlineCode>{user.identifier}</InlineCode>. This cannot
                be undone.
              </span>
              {linkedAccounts.length > 0 && (
                <span>
                  Linked accounts share their access, so the same is removed
                  from{" "}
                  {linkedAccounts.map((account, index) => (
                    <span key={account.id}>
                      {index > 0 && ", "}
                      <InlineCode>{account.identifier}</InlineCode>
                    </span>
                  ))}
                  .
                </span>
              )}
              <span>
                The account, its activity history and the entities it created
                are kept. What was removed is recorded in the audit log.
              </span>
            </div>
          </Alert>
          <ConfirmNameField
            name={user.identifier}
            value={confirm}
            onChange={setConfirm}
          />
        </div>
      }
      actions={
        <>
          <Button variant="outlined" onClick={close} disabled={loading}>
            Cancel
          </Button>
          <Button
            variant="contained"
            color="error"
            onClick={removeAccess}
            disabled={confirm !== user.identifier}
            loading={loading}
          >
            Remove access
          </Button>
        </>
      }
    />
  );
};
