import { useState, useCallback } from "react";

import {
  useForm,
  Controller,
  useFormContext,
  FormProvider,
} from "react-hook-form";
import { useNavigate } from "react-router";

import { LabelInput } from "../../common";
import { PropertyCard } from "../../common/components/cards/PropertyCard";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../common/context/ConfigContext";
import CreatePageContainer from "../../common/CreatePageContainer";
import { useCreatePageBack } from "../../common/hooks/useCreatePrefill";
import { notify, notifyError } from "../../common/hooks/useNotification";
import AzureDevopsProjects from "../../providers/azure_devops/Projects";
import AzureDevopsRepos from "../../providers/azure_devops/Repos";
import BitbucketOrganizations from "../../providers/bitbucket/Organizations";
import BitbucketRepos from "../../providers/bitbucket/Repos";
import GithubRepoInput from "../../providers/github/RepoInput";
import { GithubRepo } from "../../providers/github/types";
import { IkEntity } from "../../types";
import { Button, TextField, MenuItem } from "../../ui";
import { CREATE_WORKSPACE_MUTATION } from "../graphql";
import { WorkspaceCreate } from "../types";

const workspace_providers = ["github", "bitbucket", "azure_devops"];

const WorkspaceCreatePageInner = () => {
  const { ikApi, linkPrefix } = useConfig();
  const {
    control,
    formState: { errors },
    watch,
    getValues,
    trigger,
    handleSubmit,
    setValue,
  } = useFormContext<WorkspaceCreate>();

  const selectedProvider = watch("workspaceProvider");
  const selectedIntegration = watch("integrationId");
  const selectedOrg = watch("configuration.organization");
  const configuration = watch("configuration");
  const isGithubRepoValidated =
    selectedProvider !== "github" || !!configuration?.id;
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();
  const handleBack = useCreatePageBack("workspaces");

  const handleSave = useCallback(
    async (data: WorkspaceCreate) => {
      setSaving(true);
      const isValid = await trigger();
      if (!isValid) {
        setSaving(false);
        notifyError(new Error("Please fix the errors in the form"));
        return;
      }
      const updatedData = {
        description: data.description,
        workspaceProvider: data.workspaceProvider,
        integrationId: data.integrationId,
        labels: data.labels,
        configuration: {
          ...data.configuration,
          workspace_provider: data.workspaceProvider,
        },
      };

      ikApi
        .graphqlRequest<{ createWorkspace: { id: string; name: string } }>(
          CREATE_WORKSPACE_MUTATION,
          { input: updatedData },
        )
        .then((response) => {
          const created = response.createWorkspace;
          if (created?.id) {
            notify("Workspace created successfully", "success");
            navigate(`${linkPrefix}workspaces/${created.id}`);
          }
        })
        .catch((error: any) => {
          notifyError(error);
        })
        .finally(() => {
          setSaving(false);
        });
    },
    [ikApi, navigate, trigger, setSaving, linkPrefix],
  );

  return (
    <CreatePageContainer
      title="Create Workspace"
      bottomActions={
        <>
          <Button onClick={handleBack}>Cancel</Button>
          <Button
            variant="contained"
            onClick={handleSubmit(handleSave)}
            disabled={saving || !isGithubRepoValidated}
          >
            {saving ? "Saving..." : "Save"}
          </Button>
        </>
      }
    >
      <div className="flex w-full min-w-80 flex-col items-center">
        <PropertyCard title="Workspace Definition">
          <div>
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
              name="labels"
              control={control}
              defaultValue={[]}
              render={({ field }) => <LabelInput {...field} errors={errors} />}
            />

            <Controller
              name="workspaceProvider"
              control={control}
              rules={{ required: "Workspace provider is required" }}
              render={({ field }) => (
                <TextField
                  {...field}
                  onChange={(e) => {
                    field.onChange(e);
                    setValue("integrationId", "");
                    setValue("configuration", {});
                    setBuffer({});
                  }}
                  select
                  label="Workspace Provider"
                  required
                  error={!!errors.workspaceProvider}
                  helperText={
                    errors.workspaceProvider
                      ? errors.workspaceProvider.message
                      : "Select the workspace provider"
                  }
                  fullWidth
                  margin="normal"
                >
                  {workspace_providers.map((option) => (
                    <MenuItem key={option} value={option}>
                      {option}
                    </MenuItem>
                  ))}
                </TextField>
              )}
            />

            {selectedProvider && (
              <Controller
                name="integrationId"
                control={control}
                rules={{ required: "Integration is required" }}
                render={({ field }) => (
                  <ReferenceInput
                    ikApi={ikApi}
                    buffer={buffer}
                    setBuffer={setBuffer}
                    {...field}
                    onChange={(val: any) => {
                      field.onChange(val);
                      setValue("configuration", {});
                      setBuffer(
                        (prev: Record<string, IkEntity | IkEntity[]>) => ({
                          integrations: prev["integrations"],
                        }),
                      );
                    }}
                    entity_name="integrations"
                    filter={{
                      integration_type: "git",
                      integration_provider: selectedProvider,
                    }}
                    error={!!errors.integrationId}
                    helpertext={
                      errors.integrationId
                        ? errors.integrationId.message
                        : "Select credentials for the workspace"
                    }
                    value={field.value}
                    label="Select Integration"
                    required
                  />
                )}
              />
            )}
          </div>
        </PropertyCard>

        {selectedProvider && selectedIntegration && (
          <PropertyCard title="Workspace Configuration">
            <div>
              {selectedProvider === "bitbucket" && (
                <Controller
                  name="configuration.organization"
                  control={control}
                  defaultValue=""
                  render={({ field }) => (
                    <BitbucketOrganizations
                      ikApi={ikApi}
                      buffer={buffer}
                      setBuffer={setBuffer}
                      queryParams={{
                        integration_id: getValues("integrationId"),
                      }}
                      {...field}
                      entity_name="bitbucket_organizations"
                      filter={{
                        integration_id: getValues("integrationId"),
                      }}
                      error={!!errors.configuration?.organization}
                      helpertext={
                        errors.configuration?.organization
                          ? (errors.configuration?.organization
                              .message as string)
                          : "Select organization for the workspace"
                      }
                      value={field.value}
                      label="Select Organization"
                    />
                  )}
                />
              )}
              {selectedProvider === "github" && (
                <Controller
                  name="configuration"
                  control={control}
                  render={({ field }) => (
                    <GithubRepoInput
                      ikApi={ikApi}
                      queryParams={{
                        integration_id: getValues("integrationId"),
                      }}
                      {...field}
                      error={!!errors.configuration}
                      helpertext={
                        errors.configuration
                          ? errors.configuration.message?.toString()
                          : undefined
                      }
                      value={field.value as GithubRepo | null}
                      label="Repository URL"
                    />
                  )}
                />
              )}
              {selectedProvider === "azure_devops" && (
                <Controller
                  name="configuration.organization"
                  control={control}
                  defaultValue=""
                  render={({ field }) => (
                    <AzureDevopsProjects
                      ikApi={ikApi}
                      buffer={buffer}
                      setBuffer={setBuffer}
                      queryParams={{
                        integration_id: getValues("integrationId"),
                      }}
                      {...field}
                      value={field.value}
                      label="Project Name"
                      error={!!errors.configuration?.organization}
                      helperText={
                        errors.configuration?.organization
                          ? errors.configuration?.organization.message
                          : "Enter project for the workspace"
                      }
                    />
                  )}
                />
              )}

              {selectedOrg && (
                <>
                  {selectedProvider === "bitbucket" && (
                    <Controller
                      name="configuration"
                      control={control}
                      render={({ field }) => (
                        <BitbucketRepos
                          ikApi={ikApi}
                          buffer={buffer}
                          org={selectedOrg}
                          setBuffer={setBuffer}
                          queryParams={{
                            integration_id: getValues("integrationId"),
                          }}
                          {...field}
                          error={!!errors.configuration?.repo}
                          helpertext={
                            errors.configuration?.repo
                              ? (errors.configuration?.repo.message as string)
                              : "Select bitbucket_repo for the workspace"
                          }
                          value={field.value}
                          label="Select Repository"
                        />
                      )}
                    />
                  )}
                  {selectedProvider === "azure_devops" && (
                    <Controller
                      name="configuration"
                      control={control}
                      render={({ field }) => (
                        <AzureDevopsRepos
                          ikApi={ikApi}
                          buffer={buffer}
                          project={selectedOrg}
                          setBuffer={setBuffer}
                          queryParams={{
                            integration_id: getValues("integrationId"),
                          }}
                          {...field}
                          error={!!errors.configuration?.repo}
                          helpertext={
                            errors.configuration?.repo
                              ? (errors.configuration?.repo.message as string)
                              : "Select AzureDevops Repo for the workspace"
                          }
                          value={field.value}
                          label="Select Repository"
                        />
                      )}
                    />
                  )}
                </>
              )}
            </div>
          </PropertyCard>
        )}
      </div>
    </CreatePageContainer>
  );
};

const WorkspaceCreatePage = () => {
  const methods = useForm<WorkspaceCreate>({
    defaultValues: {
      name: "",
      description: "",
      integrationId: "",
      labels: [],
      workspaceProvider: "",
      configuration: {},
    },
    mode: "onChange",
  });

  return (
    <FormProvider {...methods}>
      <WorkspaceCreatePageInner />
    </FormProvider>
  );
};

WorkspaceCreatePage.path = "/workspaces/create";

export { WorkspaceCreatePage };
