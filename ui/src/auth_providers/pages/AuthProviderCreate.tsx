import { useState, useCallback } from "react";

import {
  Control,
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
import {
  Autocomplete,
  Switch,
  FormControlLabel,
  Button,
  TextField,
  MenuItem,
} from "../../ui";
import { renderFieldsForProvider } from "../components/AuthProviderForms";
import { CREATE_AUTH_PROVIDER_MUTATION } from "../graphql";
import { AuthProviderCreate } from "../types";

const authProviders = [
  "microsoft",
  "guest",
  "github",
  "google",
  "backstage",
  "ik_service_account",
];

const AuthProviderCreatePageInner = () => {
  const { ikApi, linkPrefix } = useConfig();
  const {
    control,
    formState: { errors },
    watch,
    trigger,
    handleSubmit,
  } = useFormContext<AuthProviderCreate>();

  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();
  const handleBack = useCreatePageBack("auth_providers");

  const selectedProvider = watch("authProvider");

  const handleSave = useCallback(
    async (data: AuthProviderCreate) => {
      setSaving(true);
      const isValid = await trigger();
      if (!isValid) {
        setSaving(false);
        notifyError(new Error("Please fix the errors in the form"));
        return;
      }
      const input = {
        ...data,
        configuration: {
          ...data.configuration,
          auth_provider: data.authProvider,
        },
      };

      try {
        const response = await ikApi.graphqlRequest<{
          createAuthProvider: { id: string };
        }>(CREATE_AUTH_PROVIDER_MUTATION, { input });
        const created = response.createAuthProvider;
        if (created?.id) {
          notify("AuthProvider created successfully", "success");
          navigate(`${linkPrefix}auth_providers/${created.id}`);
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
      title="Create Auth Provider"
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
        <PropertyCard title="Auth Provider Definition">
          <div>
            <Controller
              name="name"
              control={control}
              rules={{ required: "Name is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Name"
                  required={true}
                  error={!!errors.name}
                  helperText={
                    errors.name ? errors.name.message : "Provide a unique name"
                  }
                  fullWidth
                  margin="normal"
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
                />
              )}
            />
            <Controller
              name="authProvider"
              control={control}
              rules={{ required: "Auth provider is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  select
                  label="Auth Provider"
                  required={true}
                  error={!!errors.authProvider}
                  helperText={
                    errors.authProvider
                      ? errors.authProvider.message
                      : "Select the auth provider"
                  }
                  fullWidth
                  margin="normal"
                >
                  {authProviders.map((option) => (
                    <MenuItem key={option} value={option}>
                      {option}
                    </MenuItem>
                  ))}
                </TextField>
              )}
            />
            <Controller
              name="filterByDomain"
              control={control}
              defaultValue={[]}
              render={({ field }) => (
                <Autocomplete
                  multiple
                  freeSolo
                  options={[] as string[]}
                  value={field.value}
                  onChange={(_event, newValue) => field.onChange(newValue)}
                  label="Filter By Domain"
                  error={!!errors.filterByDomain}
                  helperText={
                    errors.filterByDomain
                      ? errors.filterByDomain.message
                      : "Add filter by domain and press Enter"
                  }
                  fullWidth
                  margin="normal"
                />
              )}
            />
            <Controller
              name="enabled"
              control={control}
              defaultValue={false}
              render={({ field }) => (
                <FormControlLabel
                  className="-ml-[3.5px]"
                  control={<Switch {...field} checked={field.value} />}
                  label="Enabled"
                />
              )}
            />
          </div>
        </PropertyCard>
        {selectedProvider && (
          <PropertyCard title="Configuration">
            <div>
              {renderFieldsForProvider(
                selectedProvider,
                control as Control<any>,
                errors,
              )}
            </div>
          </PropertyCard>
        )}
      </div>
    </CreatePageContainer>
  );
};

export const AuthProviderCreatePage = () => {
  const methods = useForm<AuthProviderCreate>({
    defaultValues: {
      name: "",
      description: "",
      authProvider: "",
      configuration: {},
      filterByDomain: [],
      enabled: true,
    },
    mode: "onChange",
  });

  return (
    <FormProvider {...methods}>
      <AuthProviderCreatePageInner />
    </FormProvider>
  );
};

AuthProviderCreatePage.path = "/auth_providers/create";
