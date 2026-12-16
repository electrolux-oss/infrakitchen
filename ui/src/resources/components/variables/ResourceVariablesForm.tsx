import { ReactNode, useState } from "react";

import { Controller, useFormContext } from "react-hook-form";

import { VariableCard } from "../../../common/components/fields/VariableCard";
import { HeroLockClosedIcon, HeroLockOpenIcon } from "../../../icons";
import { ValidationRule } from "../../../types";
import { Button } from "../../../ui/Button";
import { Label } from "../../../ui/Label";
import { ResourceVariableSchema } from "../../types";
import { validateResourceVariableValue } from "../../utils/validationRules";

import { InheritedTags, sameValue, sourceLabel } from "./InheritedValues";
import { ResourceVariableInput } from "./ResourceVariableInput";

export interface ResourceVariableRowProps {
  variable: ResourceVariableSchema;
  field: { value: any; name: string; onChange: (value: any) => void };
  fieldState?: Record<string, any>;
  isDisabled?: boolean;
  validationSummary?: string | null;
  status?: "existing" | "new" | "deleted";
  /** When true, applies a subtle highlight to indicate the value comes from a default */
  hasDefault?: boolean;
  /** Optional content to render instead of the default ResourceVariableInput */
  children?: ReactNode;
  inheritedVia?: string;
}

export const ResourceVariableRow = ({
  variable,
  field,
  fieldState = {},
  isDisabled = false,
  validationSummary,
  status = "existing",
  hasDefault = false,
  children,
  inheritedVia,
}: ResourceVariableRowProps) => {
  const isDeleted = status === "deleted";
  const isNew = status === "new";
  const inheritedFrom = variable.inheritedFrom;
  const configSource = inheritedFrom ? null : variable.configSource;
  const isOverride = () =>
    !!configSource && !sameValue(field.value, variable.value);
  const [overriding, setOverriding] = useState(isOverride);
  const inheritedKey = `${configSource?.name ?? ""}:${JSON.stringify(variable.value ?? null)}`;
  const [seenInheritedKey, setSeenInheritedKey] = useState(inheritedKey);
  if (seenInheritedKey !== inheritedKey) {
    setSeenInheritedKey(inheritedKey);
    setOverriding(isOverride());
  }
  const configLocked = !!configSource && !overriding;
  const inheritedTags = variable.inheritedTags ?? [];

  return (
    <VariableCard
      name={variable.name}
      required={variable.required}
      type={variable.type}
      description={variable.description}
      className={
        hasDefault
          ? "bg-[rgba(237,108,2,0.04)] dark:bg-[rgba(255,167,38,0.08)]"
          : inheritedFrom || configLocked
            ? "bg-grey-50 dark:bg-white/5"
            : undefined
      }
      chips={
        <>
          {inheritedFrom && (
            <Label size="small" label={`from ${inheritedFrom}`} />
          )}
          {configSource && (
            <Label
              size="small"
              tone={overriding ? "warning" : "default"}
              label={
                overriding ? "overridden" : `from ${sourceLabel(configSource)}`
              }
            />
          )}
          {isNew && <Label size="small" tone="info" label="Added" />}
          {isDeleted && <Label size="small" tone="warning" label="Deleted" />}
          {validationSummary && (
            <Label size="small" tone="success" label={validationSummary} />
          )}
        </>
      }
    >
      {isDeleted && (
        <p className="m-0 mb-2 text-body2 text-warning">
          This variable was deleted from the current schema.
        </p>
      )}
      {children ?? (
        <ResourceVariableInput
          isDisabled={isDisabled || !!inheritedFrom || configLocked}
          variable={variable}
          field={field}
          fieldState={fieldState}
        />
      )}
      {inheritedFrom && (
        <p className="m-0 mt-1 flex items-center gap-1 text-caption text-fg-muted">
          <HeroLockClosedIcon fontSize="small" />
          Read-only, set by {inheritedFrom}
          {inheritedVia && inheritedVia !== inheritedFrom
            ? ` through ${inheritedVia}`
            : ""}
        </p>
      )}
      {configSource && (
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-caption text-fg-muted">
          <span className="flex items-center gap-1">
            {overriding ? (
              <HeroLockOpenIcon fontSize="small" />
            ) : (
              <HeroLockClosedIcon fontSize="small" />
            )}
            {overriding
              ? `Overrides the value ${sourceLabel(configSource)} passes down in its dependency config.`
              : `Set by ${sourceLabel(configSource)}'s dependency config.`}
          </span>
          {!isDisabled && (
            <Button
              type="button"
              variant="text"
              size="small"
              onClick={() => {
                if (overriding) field.onChange(variable.value);
                setOverriding(!overriding);
              }}
            >
              {overriding ? "Use inherited value" : "Override"}
            </Button>
          )}
        </div>
      )}
      {inheritedTags.length > 0 && (
        <InheritedTags tags={inheritedTags} value={field.value} />
      )}
    </VariableCard>
  );
};

export const ResourceVariableForm = (props: {
  index: number;
  variable: ResourceVariableSchema;
  edit_mode?: boolean;
  status?: "existing" | "new" | "deleted";
  validationSummary?: string | null;
  validationRule?: ValidationRule | null;
  inheritedVia?: string;
}) => {
  const {
    index,
    variable,
    edit_mode = false,
    status = "existing",
    validationSummary,
    validationRule,
    inheritedVia,
  } = props;
  const { control } = useFormContext();
  const isDeleted = status === "deleted";

  if (variable.restricted) return null;
  if (variable.sensitive) return null;

  return (
    <Controller
      rules={{
        validate: (value) =>
          isDeleted
            ? true
            : validateResourceVariableValue(value, variable, validationRule),
      }}
      name={`variables.${index}.value`}
      control={control}
      render={({ field, fieldState }) => (
        <ResourceVariableRow
          variable={variable}
          field={field}
          fieldState={fieldState}
          isDisabled={isDeleted || (edit_mode && variable.frozen)}
          status={status}
          validationSummary={validationSummary}
          inheritedVia={inheritedVia}
        />
      )}
    />
  );
};
