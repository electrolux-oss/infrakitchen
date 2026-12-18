import { ReactNode } from "react";

import { Controller, useFormContext } from "react-hook-form";

import { VariableCard } from "../../../common/components/fields/VariableCard";
import { ValidationRule } from "../../../types";
import { Label } from "../../../ui/Label";
import { ResourceVariableSchema } from "../../types";
import { validateResourceVariableValue } from "../../utils/validationRules";

import { ResourceVariableInput } from "./ResourceVariableInput";

export type VariableStatus = "existing" | "new" | "deleted" | "updated";

const formatPreviousValue = (value: unknown) =>
  value === null || value === undefined
    ? "empty"
    : typeof value === "object"
      ? JSON.stringify(value)
      : String(value);

export interface ResourceVariableRowProps {
  variable: ResourceVariableSchema;
  field: { value: any; name: string; onChange: (value: any) => void };
  fieldState?: Record<string, any>;
  isDisabled?: boolean;
  validationSummary?: string | null;
  status?: VariableStatus;
  previousValue?: unknown;
  /** When true, applies a subtle highlight to indicate the value comes from a default */
  hasDefault?: boolean;
  /** Optional content to render instead of the default ResourceVariableInput */
  children?: ReactNode;
}

export const ResourceVariableRow = ({
  variable,
  field,
  fieldState = {},
  isDisabled = false,
  validationSummary,
  status = "existing",
  previousValue,
  hasDefault = false,
  children,
}: ResourceVariableRowProps) => {
  const isDeleted = status === "deleted";
  const isNew = status === "new";
  const isUpdated = status === "updated";

  return (
    <VariableCard
      name={variable.name}
      required={variable.required}
      type={variable.type}
      description={variable.description}
      className={
        hasDefault
          ? "bg-[rgba(237,108,2,0.04)] dark:bg-[rgba(255,167,38,0.08)]"
          : undefined
      }
      chips={
        <>
          {isNew && <Label size="small" tone="info" label="Added" />}
          {isDeleted && <Label size="small" tone="warning" label="Deleted" />}
          {isUpdated && (
            <Label size="small" tone="info" label="Updated from parents" />
          )}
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
      {isUpdated && (
        <p className="m-0 mb-2 text-body2 text-fg-muted">
          Previously {formatPreviousValue(previousValue)}, from the old parents.
        </p>
      )}
      {children ?? (
        <ResourceVariableInput
          isDisabled={isDisabled}
          variable={variable}
          field={field}
          fieldState={fieldState}
        />
      )}
    </VariableCard>
  );
};

export const ResourceVariableForm = (props: {
  index: number;
  variable: ResourceVariableSchema;
  edit_mode?: boolean;
  status?: VariableStatus;
  previousValue?: unknown;
  validationSummary?: string | null;
  validationRule?: ValidationRule | null;
}) => {
  const {
    index,
    variable,
    edit_mode = false,
    status = "existing",
    previousValue,
    validationSummary,
    validationRule,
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
          previousValue={previousValue}
          validationSummary={validationSummary}
        />
      )}
    />
  );
};
