import { useCallback, useId, useState } from "react";

import { Controller, useForm } from "react-hook-form";

import { CommonDialog } from "../../../common";
import ReferenceSearchInput from "../../../common/components/inputs/ReferenceSearchInput";
import { useConfig } from "../../../common/context/ConfigContext";
import { notify, notifyError } from "../../../common/hooks/useNotification";
import { IkEntity } from "../../../types";
import { Button } from "../../../ui";
import { ACTIVE_USERS_FILTER } from "../../../users/graphql";
import { ASSIGN_USER_TO_ROLE_MUTATION } from "../../graphql/mutations";

interface RoleCreateProps {
  userId?: string;
  roleName?: string;
  onClose?: () => void;
  onSuccess?: () => void;
  formId?: string;
}

interface FormValues {
  role: string;
  userId: string;
}

export const AssignUserToRole = (props: RoleCreateProps) => {
  const { userId, roleName, onClose, onSuccess, formId } = props;
  const { ikApi } = useConfig();
  const {
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<FormValues>({
    mode: "onChange",
    defaultValues: {
      role: roleName || "",
      userId: userId || "",
    },
  });

  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const onSubmit = useCallback(
    (data: any) => {
      if (!data["role"] || !data["userId"]) {
        notifyError(new Error("Both Role and User must be selected."));
        return;
      }
      ikApi
        .graphqlRequest<{ assignUserToRole: { id: string } }>(
          ASSIGN_USER_TO_ROLE_MUTATION,
          {
            roleId: data["role"],
            userId: data["userId"],
          },
        )
        .then((response) => {
          if (response.assignUserToRole.id) {
            notify(`Role assigned successfully`, "success");
            onSuccess?.();
            onClose?.();

            return response;
          }
        })
        .catch((error: any) => {
          notifyError(error);
        });
    },
    [ikApi, onClose, onSuccess],
  );

  const generatedFormId = useId();
  const resolvedFormId = formId ?? generatedFormId;

  return (
    <div className="w-[50%]">
      <form id={resolvedFormId} onSubmit={handleSubmit(onSubmit)}>
        {userId && (
          <Controller
            name="role"
            control={control}
            render={({ field }) => (
              <ReferenceSearchInput
                {...field}
                ikApi={ikApi}
                entity_name="permissions/roles"
                showFields={["v1"]}
                searchField="v1"
                error={!!errors.role}
                helpertext={errors.role ? errors.role.message : ""}
                buffer={buffer}
                setBuffer={setBuffer}
                value={field.value}
                label="Select Role"
              />
            )}
          />
        )}
        {roleName && (
          <Controller
            name="userId"
            control={control}
            render={({ field }) => (
              <ReferenceSearchInput
                {...field}
                ikApi={ikApi}
                entity_name="users"
                filter={ACTIVE_USERS_FILTER}
                showFields={["identifier", "provider"]}
                searchField="identifier"
                error={!!errors.userId}
                helpertext={errors.userId ? errors.userId.message : ""}
                buffer={buffer}
                setBuffer={setBuffer}
                value={field.value}
                label="Select User"
              />
            )}
          />
        )}
      </form>
    </div>
  );
};

interface UserRoleCreateProps {
  userId?: string;
  roleName?: string;
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export const UserRoleCreateDialog = (props: UserRoleCreateProps) => {
  const { userId, roleName, onClose, onSuccess, open } = props;
  const formId = useId();

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={roleName ? "Assign User to Role" : "Assign Role to User"}
      actions={
        <Button type="submit" form={formId} variant="contained">
          Assign
        </Button>
      }
      content={
        <AssignUserToRole
          userId={userId}
          roleName={roleName}
          onClose={onClose}
          onSuccess={onSuccess}
          formId={formId}
        />
      }
    />
  );
};
