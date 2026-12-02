import { useState, useCallback } from "react";

import {
  useForm,
  Controller,
  useFormContext,
  FormProvider,
} from "react-hook-form";
import { useNavigate } from "react-router";

import { PropertyCard } from "../../common/components/cards/PropertyCard";
import { useConfig } from "../../common/context/ConfigContext";
import CreatePageContainer from "../../common/CreatePageContainer";
import { useCreatePageBack } from "../../common/hooks/useCreatePrefill";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, TextField } from "../../ui";
import { CREATE_USER_MUTATION } from "../graphql";
import { UserCreate } from "../types";

const UserCreatePageInner = () => {
  const { ikApi, linkPrefix } = useConfig();
  const {
    control,
    formState: { errors },
    trigger,
    handleSubmit,
  } = useFormContext<UserCreate>();

  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();
  const handleBack = useCreatePageBack("users");

  const handleSave = useCallback(
    async (data: UserCreate) => {
      setSaving(true);
      const isValid = await trigger();
      if (!isValid) {
        setSaving(false);
        notifyError(new Error("Please fix the errors in the form"));
        return;
      }

      try {
        const response = await ikApi.graphqlRequest<{
          createUser: { id: string; identifier: string };
        }>(CREATE_USER_MUTATION, { input: data });
        if (response.createUser?.id) {
          notify("User created successfully", "success");
          navigate(`${linkPrefix}users/${response.createUser.id}`);
        }
      } catch (error: any) {
        notifyError(error);
      } finally {
        setSaving(false);
      }
    },
    [ikApi, navigate, trigger, setSaving, linkPrefix],
  );

  return (
    <CreatePageContainer
      title="Create Service Account User"
      bottomActions={
        <>
          <Button onClick={handleBack}>Cancel</Button>
          <Button variant="contained" onClick={handleSubmit(handleSave)}>
            {saving ? "Saving..." : "Save"}
          </Button>
        </>
      }
    >
      <div className="flex w-full min-w-80 flex-col items-center">
        <PropertyCard title="User Definition">
          <div>
            <Controller
              name="identifier"
              control={control}
              rules={{ required: "Name is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Identifier"
                  error={!!errors.identifier}
                  helperText={
                    errors.identifier
                      ? errors.identifier.message
                      : "Name of the user"
                  }
                  fullWidth
                  margin="normal"
                  inputProps={{ "aria-label": "User identifier" }}
                />
              )}
            />
            <Controller
              name="description"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Description"
                  error={!!errors.description}
                  helperText={
                    errors.description
                      ? errors.description.message
                      : "Provide a short description"
                  }
                  fullWidth
                  margin="normal"
                  inputProps={{ "aria-label": "User description" }}
                />
              )}
            />
            <Controller
              name="password"
              control={control}
              rules={{ required: "Password is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Password"
                  error={!!errors.password}
                  type="password"
                  helperText={
                    errors.password
                      ? errors.password.message
                      : "Password for the user"
                  }
                  fullWidth
                  margin="normal"
                  inputProps={{ "aria-label": "User password" }}
                />
              )}
            />
          </div>
        </PropertyCard>
      </div>
    </CreatePageContainer>
  );
};

const UserCreatePage = () => {
  const methods = useForm<UserCreate>({
    defaultValues: {
      identifier: "",
      description: "",
      password: "",
    },
    mode: "onChange",
  });

  return (
    <FormProvider {...methods}>
      <UserCreatePageInner />
    </FormProvider>
  );
};

UserCreatePage.path = "/users/create";

export { UserCreatePage };
