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
import {
  GqlResource,
  RESOURCE_TEMPLATE_INPUT_SOURCES_QUERY,
  RESOURCE_VARIABLE_SCHEMA_QUERY,
} from "../../graphql";
import { ResourceVariableSchema, VariableInput } from "../../types";
import { buildValidationRuleMaps } from "../../utils/validationRules";

import { ResourceVariableForm } from "./ResourceVariablesForm";
import {
  groupReferencesByParent,
  SourceParentBox,
  SourceReference,
  TemplateAncestor,
} from "./SourceParentBox";

interface VariablesFormData {
  variables: VariableInput[];
}

type VariableStatus = "existing" | "new" | "deleted";

export interface ResourceVariablesEditDialogProps {
  open: boolean;
  onClose: () => void;
  resource: GqlResource;
  onSave: (
    variables: VariableInput[],
    sourceCodeVersionId?: string | null,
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
    (schemaList: ResourceVariableSchema[]) => {
      const savedByName = savedVariables.reduce(
        (acc, variable) => {
          acc[variable.name] = variable;
          return acc;
        },
        {} as Record<string, VariableInput>,
      );
      const schemaByName = getSchemaObject(schemaList);
      const statusByName: Record<string, VariableStatus> = {};

      const mergedVariables = [...schemaList]
        .sort((left, right) => left.index - right.index)
        .map((schemaVariable) => {
          const savedVariable = savedByName[schemaVariable.name];

          statusByName[schemaVariable.name] = savedVariable
            ? "existing"
            : "new";

          return {
            name: schemaVariable.name,
            value:
              savedVariable && !schemaVariable.inheritedFrom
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

      return { mergedVariables, statusByName };
    },
    [getSchemaObject, savedVariables],
  );

  const loadSchema = useCallback(
    async (versionId: string | null) => {
      if (!versionId) return;

      setLoadingSchema(true);
      try {
        const { resourceVariableSchema } = await ikApi.graphqlRequest<{
          resourceVariableSchema: ResourceVariableSchema[];
        }>(RESOURCE_VARIABLE_SCHEMA_QUERY, {
          sourceCodeVersionId: versionId,
          parentResourceIds: resource.parents?.map((p) => p.id) || [],
          projectId: resource.project?.id || null,
        });
        const schemaResponse = resourceVariableSchema.map((variable) => ({
          ...variable,
          description: variable.description || "",
        }));
        setSchema(schemaResponse);

        const { mergedVariables, statusByName } =
          reconcileVariables(schemaResponse);
        reset({ variables: mergedVariables });
        setVariableStatusByName(statusByName);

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
      reconcileVariables,
      resource.parents,
      resource.project?.id,
      resource.template?.id,
      reset,
    ],
  );

  useEffect(() => {
    if (open) {
      setSelectedVersionId(initialVersionId);
      reset({ variables: savedVariables });
    }
  }, [initialVersionId, open, reset, savedVariables]);

  useEffect(() => {
    if (open && effectiveVersionId) {
      loadSchema(effectiveVersionId);
    }
  }, [open, effectiveVersionId, loadSchema]);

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
        );
        onClose();
      } catch {
        // Error surfaced by onSave; keep dialog open
      } finally {
        setSaving(false);
      }
    },
    [onSave, onClose, variableStatusByName, versionChanged, selectedVersionId],
  );

  const handleInvalid = useCallback(() => {
    notifyError(new Error("Please fill in all required fields"));
  }, []);

  const [inputSources, setInputSources] = useState<{
    references: SourceReference[];
    ancestors: TemplateAncestor[];
  }>({ references: [], ancestors: [] });
  const templateId = resource.template?.id;
  useEffect(() => {
    if (!open || !templateId) return;
    let cancelled = false;
    ikApi
      .graphqlRequest<{
        templatePorts: {
          template: { id: string };
          references: SourceReference[];
          ancestors: TemplateAncestor[];
        }[];
      }>(RESOURCE_TEMPLATE_INPUT_SOURCES_QUERY, { templateIds: [templateId] })
      .then(({ templatePorts }) => {
        if (cancelled) return;
        const ports = templatePorts.find(
          (item) => String(item.template.id) === String(templateId),
        );
        setInputSources({
          references: ports?.references ?? [],
          ancestors: ports?.ancestors ?? [],
        });
      })
      .catch(notifyError);
    return () => {
      cancelled = true;
    };
  }, [ikApi, open, templateId]);

  const sourceGroups = useMemo(() => {
    const groups = new Map<
      string,
      { templateName: string; resourceNames: string[] }
    >();
    for (const parent of resource.parents ?? []) {
      const parentTemplateId = parent.template?.id;
      if (!parentTemplateId) continue;
      const group = groups.get(String(parentTemplateId)) ?? {
        templateName: parent.template?.name ?? parent.name,
        resourceNames: [],
      };
      group.resourceNames.push(parent.name);
      groups.set(String(parentTemplateId), group);
    }
    const referencesByParent = groupReferencesByParent(
      inputSources.references,
      inputSources.ancestors,
      [...groups.keys()],
      new Set(schema.map((variable) => variable.name)),
    );
    return [...groups.entries()]
      .map(([parentTemplateId, group]) => ({
        ...group,
        templateId: parentTemplateId,
        references: referencesByParent[parentTemplateId] ?? [],
      }))
      .filter((group) => group.references.length > 0)
      .sort((left, right) =>
        left.templateName.localeCompare(right.templateName),
      );
  }, [resource.parents, inputSources, schema]);

  const sourcedInputs = useMemo(
    () =>
      new Set(
        sourceGroups.flatMap((group) =>
          group.references.map((reference) => reference.inputConfigName),
        ),
      ),
    [sourceGroups],
  );

  const savedValueByName = useMemo(
    () =>
      Object.fromEntries(
        savedVariables.map((variable) => [variable.name, variable.value]),
      ) as Record<string, unknown>,
    [savedVariables],
  );

  const renderField = (
    field: (typeof fields)[number],
    index: number,
    inheritedVia?: string,
  ) => {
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
    const hasSavedValue =
      !!schemaVariable.inheritedFrom &&
      Object.prototype.hasOwnProperty.call(savedValueByName, field.name);

    return (
      <ResourceVariableForm
        key={field.id}
        index={index}
        edit_mode={!allowFrozenVariableChanges}
        variable={schemaVariable}
        inheritedVia={inheritedVia}
        savedValue={
          hasSavedValue ? { value: savedValueByName[field.name] } : undefined
        }
        status={variableStatus}
        validationSummary={
          variableStatus === "deleted"
            ? null
            : validationRuleSummaryByVariable[field.name] || null
        }
        validationRule={
          variableStatus === "deleted"
            ? null
            : validationRuleByVariable[field.name] || null
        }
      />
    );
  };

  const otherFields = fields
    .map((field, index) => ({ field, index }))
    .filter(
      ({ field }) =>
        variableStatusByName[field.name] === "deleted" ||
        !sourcedInputs.has(field.name),
    );

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>Edit Configuration</DialogTitle>
      <DialogContent>
        <div className="mt-2 mb-6">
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
                {sourceGroups.map((group) => (
                  <SourceParentBox
                    key={group.templateId}
                    templateName={group.templateName}
                    references={group.references}
                    picker={
                      <p className="m-0 text-body2 text-fg">
                        <span className="text-fg-muted">Resource: </span>
                        {group.resourceNames.join(", ")}
                      </p>
                    }
                  >
                    {fields.map((field, index) => {
                      if (variableStatusByName[field.name] === "deleted") {
                        return null;
                      }
                      const reference = group.references.find(
                        (item) => item.inputConfigName === field.name,
                      );
                      if (!reference) return null;
                      return renderField(
                        field,
                        index,
                        reference.sourceTemplateName
                          ? group.resourceNames.join(", ")
                          : undefined,
                      );
                    })}
                  </SourceParentBox>
                ))}
                {sourceGroups.length > 0 && otherFields.length > 0 && (
                  <p className="m-0 mb-1.5 text-subtitle2 font-semibold text-fg">
                    Input Variables
                  </p>
                )}
                {otherFields.map(({ field, index }) =>
                  renderField(field, index),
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
          disabled={saving || loadingSchema || !effectiveVersionId}
        >
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
};
