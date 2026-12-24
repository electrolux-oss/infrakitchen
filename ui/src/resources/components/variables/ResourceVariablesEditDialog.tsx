import { useCallback, useEffect, useMemo, useState } from "react";

import { FormProvider, useFieldArray, useForm } from "react-hook-form";

import ReferenceInput from "../../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../../common/context";
import { useEntityProvider } from "../../../common/context/EntityContext";
import { notifyError } from "../../../common/hooks/useNotification";
import { IkEntity, ValidationRule } from "../../../types";
import {
  Alert,
  Spinner,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
} from "../../../ui";
import {
  ENTITY_STATE,
  VERSION_LIFECYCLE_STATE,
} from "../../../utils/constants";
import {
  GqlValidationRulesByVariable,
  transformValidationRulesByVariable,
  VALIDATION_RULES_BY_VARIABLE_FIELDS,
} from "../../../validation_rules/graphql";
import { GqlResource, RESOURCE_VARIABLE_SCHEMA_QUERY } from "../../graphql";
import { ResourceVariableSchema, VariableInput } from "../../types";
import { buildValidationRuleMaps } from "../../utils/validationRules";
import { ResourceParentsEditor } from "../ResourceParentsEditor";

import { ResourceVariableForm, VariableStatus } from "./ResourceVariablesForm";

interface VariablesFormData {
  variables: VariableInput[];
}

const sameValue = (left: unknown, right: unknown) =>
  JSON.stringify(left ?? null) === JSON.stringify(right ?? null);

const sameIds = (left: string[], right: string[]) =>
  left.length === right.length &&
  [...left].sort().join("|") === [...right].sort().join("|");

export interface ResourceVariablesEditDialogProps {
  open: boolean;
  onClose: () => void;
  resource: GqlResource;
  onSave: (
    variables: VariableInput[],
    sourceCodeVersionId?: string | null,
    parentIds?: string[],
  ) => Promise<void>;
}

export const ResourceVariablesEditDialog = ({
  open,
  onClose,
  resource,
  onSave,
}: ResourceVariablesEditDialogProps) => {
  const { ikApi } = useConfig();
  const { pendingChanges } = useEntityProvider();
  const [schema, setSchema] = useState<ResourceVariableSchema[]>([]);
  const [saving, setSaving] = useState(false);
  const [loadingSchema, setLoadingSchema] = useState(false);
  const [variableStatusByName, setVariableStatusByName] = useState<
    Record<string, VariableStatus>
  >({});
  const [previousValueByName, setPreviousValueByName] = useState<
    Record<string, unknown>
  >({});
  const [validationRuleSummaryByVariable, setValidationRuleSummaryByVariable] =
    useState<Record<string, string>>({});
  const [validationRuleByVariable, setValidationRuleByVariable] = useState<
    Record<string, ValidationRule | null>
  >({});

  // Template version selection state
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(
    null,
  );
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const scvFilter = useMemo(
    () =>
      resource.template?.id ? { template_id: resource.template.id } : undefined,
    [resource.template?.id],
  );

  const allowFrozenVariableChanges = resource.state === ENTITY_STATE.PROVISION;

  const hasPendingVariables =
    pendingChanges !== null &&
    Object.prototype.hasOwnProperty.call(pendingChanges, "variables");
  const hasPendingSourceCodeVersion =
    pendingChanges !== null &&
    Object.prototype.hasOwnProperty.call(
      pendingChanges,
      "source_code_version_id",
    );

  const savedVariables = useMemo(
    () =>
      hasPendingVariables
        ? (((pendingChanges?.variables as VariableInput[] | null) ??
            []) as VariableInput[])
        : ((resource.variables as VariableInput[] | null) ?? []),
    [hasPendingVariables, pendingChanges, resource.variables],
  );

  const initialVersionId = useMemo(
    () =>
      hasPendingSourceCodeVersion
        ? ((pendingChanges?.source_code_version_id as string | null) ?? null)
        : (resource.sourceCodeVersion?.id ?? null),
    [
      hasPendingSourceCodeVersion,
      pendingChanges,
      resource.sourceCodeVersion?.id,
    ],
  );

  const hasPendingParents =
    pendingChanges !== null &&
    Object.prototype.hasOwnProperty.call(pendingChanges, "parents");

  const initialParentIds = useMemo(
    () =>
      hasPendingParents
        ? ((pendingChanges?.parents as string[] | null) ?? []).map(String)
        : (resource.parents ?? []).map((parent) => String(parent.id)),
    [hasPendingParents, pendingChanges, resource.parents],
  );
  const [selectedParentIds, setSelectedParentIds] =
    useState<string[]>(initialParentIds);
  const parentsChanged = !sameIds(selectedParentIds, initialParentIds);
  const [hasStaleParents, setHasStaleParents] = useState(false);

  const effectiveVersionId = selectedVersionId;
  const selectedVersion = useMemo(
    () =>
      selectedVersionId && Array.isArray(buffer["source_code_versions"])
        ? (buffer["source_code_versions"] as any[]).find(
            (version) => version.id === selectedVersionId,
          )
        : null,
    [buffer, selectedVersionId],
  );
  const isDeprecatedVersion =
    selectedVersion?.lifecycleState?.toLowerCase() ===
    VERSION_LIFECYCLE_STATE.DEPRECATED;
  const breakingChangesWarning = selectedVersion?.breakingChanges?.trim();

  const versionChanged = selectedVersionId !== initialVersionId;

  const methods = useForm<VariablesFormData>({
    mode: "onChange",
    defaultValues: {
      variables: savedVariables,
    },
  });

  const { control, handleSubmit, reset } = methods;
  const { fields } = useFieldArray({ control, name: "variables" });

  const getSchemaObject = useCallback(
    (schemaList: ResourceVariableSchema[]) => {
      return schemaList.reduce(
        (acc: Record<string, ResourceVariableSchema>, variable) => {
          acc[variable.name] = variable;
          return acc;
        },
        {},
      );
    },
    [],
  );
  const schemaObject = getSchemaObject(schema);

  const reconcileVariables = useCallback(
    (
      schemaList: ResourceVariableSchema[],
      previousSchemaList: ResourceVariableSchema[] | null,
    ) => {
      const savedByName = savedVariables.reduce(
        (acc, variable) => {
          acc[variable.name] = variable;
          return acc;
        },
        {} as Record<string, VariableInput>,
      );
      const schemaByName = getSchemaObject(schemaList);
      const previousSchemaByName = previousSchemaList
        ? getSchemaObject(previousSchemaList)
        : {};
      const statusByName: Record<string, VariableStatus> = {};
      const previousValues: Record<string, unknown> = {};

      const mergedVariables = [...schemaList]
        .sort((left, right) => left.index - right.index)
        .map((schemaVariable) => {
          const savedVariable = savedByName[schemaVariable.name];
          const previousSchemaVariable =
            previousSchemaByName[schemaVariable.name];
          const followsNewParents =
            !!savedVariable &&
            !!previousSchemaVariable &&
            sameValue(savedVariable.value, previousSchemaVariable.value) &&
            !sameValue(savedVariable.value, schemaVariable.value);

          statusByName[schemaVariable.name] = !savedVariable
            ? "new"
            : followsNewParents
              ? "updated"
              : "existing";
          if (followsNewParents) {
            previousValues[schemaVariable.name] = savedVariable.value;
          }

          return {
            name: schemaVariable.name,
            value:
              savedVariable && !followsNewParents
                ? savedVariable.value
                : schemaVariable.value,
            sensitive: schemaVariable.sensitive,
            type: schemaVariable.type,
            description: schemaVariable.description,
          } satisfies VariableInput;
        });

      savedVariables.forEach((savedVariable) => {
        if (schemaByName[savedVariable.name]) {
          return;
        }

        statusByName[savedVariable.name] = "deleted";
        mergedVariables.push(savedVariable);
      });

      return { mergedVariables, statusByName, previousValues };
    },
    [getSchemaObject, savedVariables],
  );

  const loadSchema = useCallback(
    async (versionId: string | null, parentIds: string[]) => {
      if (!versionId) return;

      const fetchSchema = async (ids: string[]) => {
        const { resourceVariableSchema } = await ikApi.graphqlRequest<{
          resourceVariableSchema: ResourceVariableSchema[];
        }>(RESOURCE_VARIABLE_SCHEMA_QUERY, {
          sourceCodeVersionId: versionId,
          parentResourceIds: ids,
          projectId: resource.project?.id || null,
        });
        return resourceVariableSchema.map((variable) => ({
          ...variable,
          description: variable.description || "",
        }));
      };

      setLoadingSchema(true);
      try {
        const parentsDiffer = !sameIds(parentIds, initialParentIds);
        const [schemaResponse, previousSchema] = await Promise.all([
          fetchSchema(parentIds),
          parentsDiffer ? fetchSchema(initialParentIds) : null,
        ]);
        setSchema(schemaResponse);

        const { mergedVariables, statusByName, previousValues } =
          reconcileVariables(schemaResponse, previousSchema);
        reset({ variables: mergedVariables });
        setVariableStatusByName(statusByName);
        setPreviousValueByName(previousValues);

        // Load validation rules
        const templateId = resource.template?.id;
        if (templateId) {
          const response = await ikApi.graphqlRequest<{
            validationRulesByTemplate: GqlValidationRulesByVariable[];
          }>(
            `query ValidationRulesForVariables($templateId: UUID!) {
              validationRulesByTemplate(templateId: $templateId) {
                ${VALIDATION_RULES_BY_VARIABLE_FIELDS}
              }
            }`,
            { templateId },
          );

          const validationData = response.validationRulesByTemplate.map((vr) =>
            transformValidationRulesByVariable(vr),
          );
          const { summaryByVariable, ruleByVariable } =
            buildValidationRuleMaps(validationData);
          setValidationRuleSummaryByVariable(summaryByVariable);
          setValidationRuleByVariable(ruleByVariable);
        } else {
          setValidationRuleSummaryByVariable({});
          setValidationRuleByVariable({});
        }
      } catch (error) {
        notifyError(error);
      } finally {
        setLoadingSchema(false);
      }
    },
    [
      ikApi,
      initialParentIds,
      reconcileVariables,
      resource.project?.id,
      resource.template?.id,
      reset,
    ],
  );

  useEffect(() => {
    setSelectedParentIds(initialParentIds);
    if (open) {
      setSelectedVersionId(initialVersionId);
      reset({ variables: savedVariables });
    }
  }, [initialParentIds, initialVersionId, open, reset, savedVariables]);

  useEffect(() => {
    if (open && effectiveVersionId) {
      loadSchema(effectiveVersionId, selectedParentIds);
    }
  }, [open, effectiveVersionId, selectedParentIds, loadSchema]);

  const handleSave = useCallback(
    async (data: VariablesFormData) => {
      setSaving(true);
      try {
        const filteredVariables = data.variables
          .filter(
            (variable) => variableStatusByName[variable.name] !== "deleted",
          )
          .map((variable) => ({
            name: variable.name,
            value: variable.value,
            sensitive: variable.sensitive,
            type: variable.type,
            description: variable.description,
          }));

        await onSave(
          filteredVariables,
          versionChanged ? selectedVersionId : undefined,
          parentsChanged ? selectedParentIds : undefined,
        );
        onClose();
      } catch {
        // Error surfaced by onSave; keep dialog open
      } finally {
        setSaving(false);
      }
    },
    [
      onSave,
      onClose,
      variableStatusByName,
      versionChanged,
      selectedVersionId,
      parentsChanged,
      selectedParentIds,
    ],
  );

  const handleInvalid = useCallback(() => {
    notifyError(new Error("Please fill in all required fields"));
  }, []);

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>Edit Configuration</DialogTitle>
      <DialogContent>
        <div className="mt-2 mb-6">
          <p className="m-0 mb-2 text-body2 text-fg-muted">
            Select the parent resources. Inputs that take their value from the
            parents are updated to the new parents&apos; values.
          </p>
          {open && (
            <ResourceParentsEditor
              resource={resource}
              value={selectedParentIds}
              onChange={setSelectedParentIds}
              onStaleSelectionChange={setHasStaleParents}
            />
          )}
        </div>
        <div className="mb-6">
          <p className="m-0 mb-2 text-body2 text-fg-muted">
            Select a template version. Variables will be reconfigured based on
            the selected version&apos;s schema.
          </p>
          <ReferenceInput
            ikApi={ikApi}
            entity_name="source_code_versions"
            showFields={["identifier"]}
            fields={[
              "id",
              "identifier",
              "status",
              "lifecycleState",
              "breakingChanges",
            ]}
            buffer={buffer}
            sort={["index", "DESC"]}
            setBuffer={setBuffer}
            getOptionDisabled={(option: any) => option.status !== "done"}
            filter={scvFilter}
            value={selectedVersionId}
            onChange={(value: string | null) => setSelectedVersionId(value)}
            label="Template Version"
          />
          {isDeprecatedVersion ? (
            <Alert className="mt-2" severity="warning">
              This template version is deprecated. Prefer an active or preview
              version unless you intentionally need the deprecated one.
            </Alert>
          ) : null}
          {breakingChangesWarning ? (
            <Alert className="mt-2" severity="warning">
              <p className="m-0 text-body2">
                This version has breaking changes. Please review the following
                before saving:
              </p>
              {breakingChangesWarning}
            </Alert>
          ) : null}
        </div>

        {loadingSchema && (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        )}

        {!loadingSchema && (
          <FormProvider {...methods}>
            {(schema.length > 0 || fields.length > 0) && (
              <div>
                {fields.map((field, index) =>
                  (() => {
                    const variableStatus = variableStatusByName[field.name];
                    const schemaVariable = schemaObject[field.name] || {
                      name: field.name,
                      type: field.type || "string",
                      description: field.description || "",
                      options: [],
                      required: false,
                      restricted: false,
                      sensitive: field.sensitive || false,
                      frozen: false,
                      unique: false,
                      value: field.value ?? null,
                      index,
                    };

                    return (
                      <ResourceVariableForm
                        key={field.id}
                        index={index}
                        edit_mode={!allowFrozenVariableChanges}
                        variable={schemaVariable}
                        status={variableStatus}
                        previousValue={previousValueByName[field.name]}
                        validationSummary={
                          variableStatus === "deleted"
                            ? null
                            : validationRuleSummaryByVariable[field.name] ||
                              null
                        }
                        validationRule={
                          variableStatus === "deleted"
                            ? null
                            : validationRuleByVariable[field.name] || null
                        }
                      />
                    );
                  })(),
                )}
              </div>
            )}
            {!loadingSchema &&
              schema.length === 0 &&
              fields.length === 0 &&
              effectiveVersionId && (
                <p className="m-0 py-4 text-body2 text-fg-muted">
                  No configurable variables for this template version.
                </p>
              )}
          </FormProvider>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button
          variant="contained"
          onClick={handleSubmit(handleSave, handleInvalid)}
          disabled={
            saving || loadingSchema || !effectiveVersionId || hasStaleParents
          }
        >
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
};
