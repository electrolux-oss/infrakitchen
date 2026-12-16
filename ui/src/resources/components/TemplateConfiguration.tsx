import { ReactNode, useCallback, useEffect, useState } from "react";

import { BaseCard } from "../../common/components/cards/BaseCard";
import { CodeBlock } from "../../common/components/code/CodeBlock";
import { InlineCode } from "../../common/components/code/InlineCode";
import { PlaceholderText } from "../../common/components/fields/PlaceholderDescription";
import { CountLabel, Label } from "../../common/components/labels";
import { PendingChangeBadge } from "../../common/components/labels/PendingChangeBadge";
import { useConfig } from "../../common/context";
import { useEntityProvider } from "../../common/context/EntityContext";
import { Button } from "../../ui";
import { GqlResource, RESOURCE_VARIABLE_SCHEMA_QUERY } from "../graphql";
import { ResourceUpdateFieldInput } from "../graphql/mutations";
import { useResourceFieldEditor } from "../hooks/useResourceFieldEditor";
import {
  ResourceVariableSchema,
  VariableInput,
  VariableOutput,
} from "../types";

import {
  InheritedTags,
  sameValue,
  sourceLabel,
} from "./variables/InheritedValues";
import { ResourceVariablesEditDialog } from "./variables/ResourceVariablesEditDialog";

export interface TemplateConfigurationProps {
  resource: GqlResource;
  /** Opens the variables / template version edit dialog. */
  onEditVariables: () => void;
}

const formatVariableValue = (value: any) => {
  if (typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }
  return String(value);
};

interface VariableSourceInfo {
  chip: ReactNode;
  note?: ReactNode;
}

const describeVariableSource = (
  variable: VariableInput,
  schemaVariable: ResourceVariableSchema | undefined,
): VariableSourceInfo | null => {
  if (!schemaVariable || variable.sensitive) return null;
  const tags = schemaVariable.inheritedTags ?? [];
  const tagsNote =
    tags.length > 0 ? (
      <InheritedTags tags={tags} value={variable.value} />
    ) : undefined;

  if (schemaVariable.inheritedFrom) {
    if (sameValue(variable.value, schemaVariable.value)) {
      return {
        chip: (
          <Label size="small" label={`from ${schemaVariable.inheritedFrom}`} />
        ),
        note: tagsNote,
      };
    }
    return {
      chip: <Label size="small" tone="warning" label="parent changed" />,
      note: (
        <>
          <p className="m-0 mt-1 text-caption text-fg-muted">
            {schemaVariable.inheritedFrom} now gives{" "}
            <span className="font-mono">
              {formatVariableValue(schemaVariable.value)}
            </span>
            . Save the configuration again to take it.
          </p>
          {tagsNote}
        </>
      ),
    };
  }

  if (schemaVariable.configSource) {
    const label = sourceLabel(schemaVariable.configSource);
    if (sameValue(variable.value, schemaVariable.value)) {
      return {
        chip: <Label size="small" label={`from ${label}`} />,
        note: tagsNote,
      };
    }
    return {
      chip: <Label size="small" tone="warning" label="overridden" />,
      note: (
        <>
          <p className="m-0 mt-1 text-caption text-fg-muted">
            {label} passes down{" "}
            <span className="font-mono">
              {formatVariableValue(schemaVariable.value)}
            </span>{" "}
            in its dependency config.
          </p>
          {tagsNote}
        </>
      ),
    };
  }

  return tagsNote ? { chip: null, note: tagsNote } : null;
};

const getSourceCodeVariables = (
  variables: VariableInput[] | VariableOutput[],
  options?: {
    showType?: boolean;
    emptyMessage?: string;
    sourceOf?: (variable: VariableInput) => VariableSourceInfo | null;
  },
) => {
  const {
    showType = false,
    emptyMessage = "No variables found.",
    sourceOf,
  } = options ?? {};

  if (!variables || variables.length === 0) {
    return <PlaceholderText text={emptyMessage} className="mx-6" />;
  }

  return (
    <div className="mr-6 ml-6">
      {[...variables]
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((variable) => {
          const source = sourceOf?.(variable as VariableInput);
          return (
            <div
              className="mb-3 rounded-surface border border-divider p-3"
              key={variable.name}
            >
              {/* Sized by the tab's width (see ResourceContent): once the cards
                share one row they get narrow, so the name and value stack
                instead of sitting side by side. */}
              <div className="grid grid-cols-1 items-center gap-4 @xl:grid-cols-[7fr_5fr] @min-[52rem]:grid-cols-1">
                <div className="min-w-0">
                  <div className="flex min-w-0 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-caption font-semibold">
                        {variable.name}
                      </span>
                      {showType && (variable as VariableInput).type && (
                        <InlineCode disableCopy>
                          {(variable as VariableInput).type}
                        </InlineCode>
                      )}
                      {variable.sensitive && (
                        <Label
                          size="small"
                          tone="secondary"
                          label="sensitive"
                        />
                      )}
                      {source?.chip}
                    </div>
                    {variable.description && (
                      <span className="text-caption text-fg-muted">
                        {variable.description}
                      </span>
                    )}
                  </div>
                </div>
                <div className="min-w-0">
                  <span className="text-caption text-fg-muted">Value</span>
                  {variable.sensitive ? (
                    <p className="m-0 text-body2 text-fg-muted italic">
                      Hidden (sensitive)
                    </p>
                  ) : variable.value === null ||
                    variable.value === undefined ? (
                    <PlaceholderText />
                  ) : (
                    <CodeBlock>{formatVariableValue(variable.value)}</CodeBlock>
                  )}
                  {source?.note}
                </div>
              </div>
            </div>
          );
        })}
    </div>
  );
};

/**
 * Variables/template-version edit dialog wired to the resource update
 * mutation. Mounted once at page level so both the Input Variables card and
 * the sidebar's Template Version field can open it from any tab.
 */
export const ResourceVariablesEditor = ({
  resource,
  open,
  onClose,
}: {
  resource: GqlResource;
  open: boolean;
  onClose: () => void;
}) => {
  const { saveField } = useResourceFieldEditor(resource);

  const handleVariablesSave = useCallback(
    async (variables: VariableInput[], sourceCodeVersionId?: string | null) => {
      const input: ResourceUpdateFieldInput = { variables };
      if (sourceCodeVersionId !== undefined) {
        input.sourceCodeVersionId = sourceCodeVersionId;
      }
      await saveField(input);
    },
    [saveField],
  );

  return (
    <ResourceVariablesEditDialog
      open={open}
      onClose={onClose}
      resource={resource}
      onSave={handleVariablesSave}
    />
  );
};

export const TemplateConfiguration = ({
  resource,
  onEditVariables,
}: TemplateConfigurationProps) => {
  const { hasPendingChange } = useEntityProvider();
  const { canEdit } = useResourceFieldEditor(resource);
  const { ikApi } = useConfig();
  const [schemaByName, setSchemaByName] = useState<Record<
    string,
    ResourceVariableSchema
  > | null>(null);

  const isAbstract = resource.abstract !== false;
  const versionId = resource.sourceCodeVersion?.id ?? null;
  const parentIdsKey = (resource.parents ?? []).map((p) => p.id).join(",");
  const projectId = resource.project?.id ?? null;

  useEffect(() => {
    if (isAbstract || !versionId) {
      setSchemaByName(null);
      return;
    }
    let cancelled = false;
    ikApi
      .graphqlRequest<{ resourceVariableSchema: ResourceVariableSchema[] }>(
        RESOURCE_VARIABLE_SCHEMA_QUERY,
        {
          sourceCodeVersionId: versionId,
          parentResourceIds: parentIdsKey ? parentIdsKey.split(",") : [],
          projectId,
        },
      )
      .then(({ resourceVariableSchema }) => {
        if (cancelled) return;
        setSchemaByName(
          Object.fromEntries(
            resourceVariableSchema.map((variable) => [variable.name, variable]),
          ),
        );
      })
      .catch(() => {
        if (!cancelled) setSchemaByName(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ikApi, isAbstract, versionId, parentIdsKey, projectId]);

  // Rendered as sibling cards (no wrapper) so the parent grid can lay them
  // out next to the dependency configuration on wide screens.
  if (isAbstract) return null;

  return (
    <>
      <BaseCard
        name={
          <div className="flex flex-col items-start gap-1">
            {/* Inherit the card-title styling so this header matches the
                    plain-string titles used by the other overview cards. */}
            <CountLabel
              label="Input Variables"
              count={resource.variables?.length ?? 0}
            />
            {hasPendingChange("variables") && <PendingChangeBadge />}
          </div>
        }
        actions={
          <Button onClick={onEditVariables} disabled={!canEdit}>
            Edit Configuration
          </Button>
        }
      >
        <div className="col-span-full">
          {getSourceCodeVariables(resource.variables as VariableInput[], {
            showType: true,
            emptyMessage: "No input variables.",
            sourceOf: schemaByName
              ? (variable) =>
                  describeVariableSource(variable, schemaByName[variable.name])
              : undefined,
          })}
        </div>
      </BaseCard>
      <BaseCard
        name={
          <CountLabel
            label="Output Values"
            count={resource.outputs?.length ?? 0}
          />
        }
      >
        <div className="col-span-full">
          {getSourceCodeVariables(resource.outputs as VariableOutput[], {
            emptyMessage: "No output values.",
          })}
        </div>
      </BaseCard>
    </>
  );
};
