import { useState, useCallback } from "react";

import {
  useForm,
  Controller,
  useFormContext,
  FormProvider,
} from "react-hook-form";
import { useNavigate } from "react-router";

import { PropertyCard } from "../../common/components/cards/PropertyCard";
import ReferenceSearchInput from "../../common/components/inputs/ReferenceSearchInput";
import { useConfig } from "../../common/context/ConfigContext";
import CreatePageContainer from "../../common/CreatePageContainer";
import { useCreatePageBack } from "../../common/hooks/useCreatePrefill";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { CREATE_ROLE_MUTATION } from "../../permissions/graphql/mutations";
import { IkEntity } from "../../types";
import { Button, TextField } from "../../ui";
import { ACTIVE_USERS_FILTER } from "../../users/graphql";
import { RoleCreate } from "../types";

const RoleCreatePageInner = () => {
  const { ikApi, linkPrefix } = useConfig();
  const {
    control,
    formState: { errors },
    handleSubmit,
  } = useFormContext<RoleCreate>();

  const navigate = useNavigate();
  const handleBack = useCreatePageBack("roles");

  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const handleSave = useCallback(
    async (data: RoleCreate) => {
      try {
        const response = await ikApi.graphqlRequest<{
          createRole: { id: string; v1: string };
        }>(CREATE_ROLE_MUTATION, {
          input: {
            userId: data.userId,
            role: data.role,
          },
        });
        const createdRole = response.createRole;
        if (createdRole.id) {
          notify(`Role created successfully: ${createdRole.v1}`, "success");
          navigate(`${linkPrefix}roles/${createdRole.v1}`);
        }
      } catch (error: any) {
        notifyError(error);
      }
    },
    [ikApi, navigate, linkPrefix],
  );

  return (
    <CreatePageContainer
      title="Create Role"
      bottomActions={
        <>
          <Button onClick={handleBack}>Cancel</Button>
          <Button variant="contained" onClick={handleSubmit(handleSave)}>
            Save
          </Button>
        </>
      }
    >
      <div className="flex w-full min-w-80 flex-col items-center">
        <PropertyCard title="Role Details">
          <div>
            <Controller
              name="role"
              control={control}
              rules={{ required: "Role name is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Role Name"
                  error={!!errors.role}
                  fullWidth
                  margin="normal"
                  inputProps={{ "aria-label": "Role name" }}
                />
              )}
            />
            <Controller
              name="userId"
              control={control}
              rules={{ required: "User is required" }}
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
          </div>
        </PropertyCard>
      </div>
    </CreatePageContainer>
  );
};

const RoleCreatePage = () => {
  const form = useForm<RoleCreate>({
    defaultValues: {
      role: "",
      userId: "",
    },
    mode: "onChange",
  });

  return (
    <FormProvider {...form}>
      <RoleCreatePageInner />
    </FormProvider>
  );
};

RoleCreatePage.path = "/roles/create";

export { RoleCreatePage };
