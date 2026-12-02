import { useState, useCallback } from "react";

import {
  useForm,
  Controller,
  useFormContext,
  FormProvider,
} from "react-hook-form";
import { useNavigate } from "react-router";

import { LabelInput, useCreatePageBack, useCreatePrefill } from "../../common";
import { PropertyCard } from "../../common/components/cards/PropertyCard";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../common/context/ConfigContext";
import CreatePageContainer from "../../common/CreatePageContainer";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { IkEntity } from "../../types";
import { Button, TextField, MenuItem } from "../../ui";
import { CREATE_SOURCE_CODE_MUTATION } from "../graphql";
import { SourceCodeCreate } from "../types";

const SOURCE_CODE_LANGUAGES = ["opentofu"];

const SourceCodeCreatePageInner = () => {
  const { ikApi, linkPrefix, globalConfig } = useConfig();
  const {
    control,
    formState: { errors },
    trigger,
    watch,
    handleSubmit,
    setValue,
  } = useFormContext<SourceCodeCreate>();

  const [saving, setSaving] = useState(false);
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const watchedSourceCodeProvider = watch("sourceCodeProvider");
  const navigate = useNavigate();

  const handleSave = useCallback(
    async (data: SourceCodeCreate) => {
      setSaving(true);
      const isValid = await trigger();
      if (!isValid) {
        setSaving(false);
        notifyError(new Error("Please fix the errors in the form"));
        return;
      }

      try {
        const response = await ikApi.graphqlRequest<{
          createSourceCode: { id: string };
        }>(CREATE_SOURCE_CODE_MUTATION, { input: data });
        const createdSourceCode = response.createSourceCode;
        if (createdSourceCode?.id) {
          notify("Code repository imported successfully", "success");
          navigate(`${linkPrefix}source_codes/${createdSourceCode.id}`);
        }
      } catch (error: any) {
        notifyError(error);
      } finally {
        setSaving(false);
      }
    },
    [ikApi, linkPrefix, trigger, navigate],
  );

  const handleBack = useCreatePageBack("source_codes");

  return (
    <CreatePageContainer
      title="Import Code Repository"
      bottomActions={
        <>
          <Button onClick={handleBack}>Cancel</Button>
          <Button variant="contained" onClick={handleSubmit(handleSave)}>
            {saving ? "Importing..." : "Import"}
          </Button>
        </>
      }
    >
      <div className="flex w-full min-w-80 flex-col items-center">
        <PropertyCard title="Repository Details">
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
                  inputProps={{ "aria-label": "Source code description" }}
                />
              )}
            />
            <Controller
              name="sourceCodeUrl"
              control={control}
              rules={{
                required: "Source code URL is required",
              }}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Repository URL"
                  required
                  error={!!errors.sourceCodeUrl}
                  helperText={
                    errors.sourceCodeUrl
                      ? errors.sourceCodeUrl.message
                      : "The URL of the repository, e.g., https://github.com/user/repo"
                  }
                  fullWidth
                  margin="normal"
                  inputProps={{ "aria-label": "Repository URL" }}
                />
              )}
            />
            <Controller
              name="sourceCodeProvider"
              control={control}
              rules={{
                required: "Repository provider is required",
              }}
              render={({ field }) => (
                <TextField
                  {...field}
                  onChange={(event) => {
                    field.onChange(event);
                    // The integration list is filtered by provider, so an
                    // earlier pick would stay selected but hidden.
                    setValue("integrationId", null);
                  }}
                  select
                  label="Repository Provider"
                  required
                  fullWidth
                  margin="normal"
                  error={!!errors.sourceCodeProvider}
                  helperText={errors.sourceCodeProvider?.message}
                  selectProps={{
                    inputProps: {
                      "aria-label": "Repository provider",
                    },
                  }}
                >
                  {globalConfig?.git_provider_registry?.map((type: string) => (
                    <MenuItem key={type} value={type}>
                      {type}
                    </MenuItem>
                  ))}
                </TextField>
              )}
            />
            <Controller
              name="sourceCodeLanguage"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  select
                  label="Source Code Language"
                  fullWidth
                  disabled
                  margin="normal"
                  error={!!errors.sourceCodeLanguage}
                  helperText={errors.sourceCodeLanguage?.message}
                  selectProps={{
                    inputProps: {
                      "aria-label": "Source code language",
                    },
                  }}
                >
                  {SOURCE_CODE_LANGUAGES.map((type) => (
                    <MenuItem key={type} value={type}>
                      {type}
                    </MenuItem>
                  ))}
                </TextField>
              )}
            />
            {watchedSourceCodeProvider && (
              <Controller
                name="integrationId"
                control={control}
                render={({ field }) => (
                  <ReferenceInput
                    ikApi={ikApi}
                    buffer={buffer}
                    setBuffer={setBuffer}
                    {...field}
                    entity_name="integrations"
                    filter={{
                      integration_type: "git",
                      integration_provider: [
                        watchedSourceCodeProvider,
                        `${watchedSourceCodeProvider}_ssh`,
                      ],
                    }}
                    error={!!errors.integrationId}
                    helpertext={
                      errors.integrationId
                        ? errors.integrationId.message
                        : "Select integration for the repository"
                    }
                    value={field.value}
                    label="Select Integration"
                  />
                )}
              />
            )}
            <Controller
              name="labels"
              control={control}
              defaultValue={[]}
              render={({ field }) => <LabelInput {...field} errors={errors} />}
            />
          </div>
        </PropertyCard>
      </div>
    </CreatePageContainer>
  );
};

export const SourceCodeCreatePage = () => {
  const prefill = useCreatePrefill();
  const methods = useForm<SourceCodeCreate>({
    defaultValues: {
      description: "",
      sourceCodeUrl: "",
      sourceCodeProvider: prefill.source_code_provider ?? "",
      sourceCodeLanguage: "opentofu",
      integrationId: prefill.integration_id ?? null,
      labels: [],
    },
    mode: "onChange",
  });

  return (
    <FormProvider {...methods}>
      <SourceCodeCreatePageInner />
    </FormProvider>
  );
};

SourceCodeCreatePage.path = "/source_codes/create";
