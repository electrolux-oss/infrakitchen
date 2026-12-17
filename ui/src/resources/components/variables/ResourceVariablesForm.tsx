import { ReactNode, useEffect, useRef, useState } from "react";

import { Controller, useFormContext } from "react-hook-form";

import { VariableCard } from "../../../common/components/fields/VariableCard";
import { HeroLockClosedIcon, HeroLockOpenIcon } from "../../../icons";
import { ValidationRule } from "../../../types";
import { Button } from "../../../ui/Button";
import { Label } from "../../../ui/Label";
import { ResourceVariableSchema } from "../../types";
import { validateResourceVariableValue } from "../../utils/validationRules";

import {
  formatInheritedValue,
  InheritedTags,
  sameValue,
  sourceLabel,
} from "./InheritedValues";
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
  awaitingParent?: string;
  savedValue?: { value: any };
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
  awaitingParent,
  savedValue,
}: ResourceVariableRowProps) => {
  const isDeleted = status === "deleted";
  const isNew = status === "new";
  const inheritedFrom = variable.inheritedFrom;
  const parentLocked = !!inheritedFrom || !!awaitingParent;
  const configSource = inheritedFrom ? null : variable.configSource;
  const differsFromInherited = !sameValue(field.value, variable.value);
  const [unlocked, setUnlocked] = useState(
    () => !!configSource && differsFromInherited,
  );
  const inheritedKey = `${configSource?.name ?? ""}:${JSON.stringify(variable.value ?? null)}`;
  const [seenInheritedKey, setSeenInheritedKey] = useState(inheritedKey);
  if (seenInheritedKey !== inheritedKey) {
    setSeenInheritedKey(inheritedKey);
    setUnlocked(!!configSource && differsFromInherited);
  }
  const overridden = !!configSource && differsFromInherited;
  const configLocked = !!configSource && !unlocked;
  const parentChanged =
    !!inheritedFrom &&
    savedValue !== undefined &&
    !sameValue(savedValue.value, field.value);
  const inheritedTags = variable.inheritedTags ?? [];

  const inputRef = useRef<HTMLDivElement>(null);
  const focusOnUnlock = useRef(false);
  useEffect(() => {
    if (!unlocked || !focusOnUnlock.current) return;
    focusOnUnlock.current = false;
    inputRef.current
      ?.querySelector<HTMLElement>(
        "input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [contenteditable='true'], [role='combobox']",
      )
      ?.focus();
  }, [unlocked]);

  return (
    <VariableCard
      name={variable.name}
      required={variable.required}
      type={variable.type}
      description={variable.description}
      className={
        hasDefault
          ? "bg-[rgba(237,108,2,0.04)] dark:bg-[rgba(255,167,38,0.08)]"
          : parentLocked || configLocked
            ? "bg-grey-50 dark:bg-white/5"
            : undefined
      }
      chips={
        <>
          {inheritedFrom && (
            <Label size="small" label={`from ${inheritedFrom}`} />
          )}
          {parentChanged && (
            <Label size="small" tone="warning" label="parent changed" />
          )}
          {configSource && (
            <Label
              size="small"
              tone={overridden ? "warning" : "default"}
              label={
                overridden ? "overridden" : `from ${sourceLabel(configSource)}`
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
      <div ref={inputRef}>
        {children ?? (
          <ResourceVariableInput
            isDisabled={isDisabled || parentLocked || configLocked}
            variable={variable}
            field={field}
            fieldState={fieldState}
          />
        )}
      </div>
      {inheritedFrom && (
        <p className="m-0 mt-1 flex items-center gap-1 text-caption text-fg-muted">
          <HeroLockClosedIcon fontSize="small" />
          Read-only, set by {inheritedFrom}
          {inheritedVia && inheritedVia !== inheritedFrom
            ? ` through ${inheritedVia}`
            : ""}
          {variable.value == null ? ", which has no value for it yet" : ""}
        </p>
      )}
      {!inheritedFrom && awaitingParent && (
        <p className="m-0 mt-1 flex items-center gap-1 text-caption text-fg-muted">
          <HeroLockClosedIcon fontSize="small" />
          Read-only, set by the {awaitingParent} resource you pick
        </p>
      )}
      {parentChanged && savedValue && (
        <p className="m-0 mt-1 text-caption text-fg-muted">
          Was{" "}
          <span className="font-mono">
            {formatInheritedValue(savedValue.value)}
          </span>
          {isDisabled && variable.frozen
            ? `. This input is frozen, so saving fails while ${inheritedFrom} gives a different value.`
            : ", will take the new value when you save."}
        </p>
      )}
      {configSource && (
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-caption text-fg-muted">
          <span className="flex items-center gap-1">
            {unlocked ? (
              <HeroLockOpenIcon fontSize="small" />
            ) : (
              <HeroLockClosedIcon fontSize="small" />
            )}
            {overridden
              ? `Overrides the value from ${sourceLabel(configSource)}`
              : `Passed down by ${sourceLabel(configSource)}`}
          </span>
          {!isDisabled && (
            <Button
              type="button"
              variant="outlined"
              size="small"
              onClick={() => {
                if (unlocked) {
                  field.onChange(variable.value);
                } else {
                  focusOnUnlock.current = true;
                }
                setUnlocked(!unlocked);
              }}
            >
              {unlocked ? "Use inherited value" : "Override"}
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
  awaitingParent?: string;
  savedValue?: { value: any };
}) => {
  const {
    index,
    variable,
    edit_mode = false,
    status = "existing",
    validationSummary,
    validationRule,
    inheritedVia,
    awaitingParent,
    savedValue,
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
          awaitingParent={awaitingParent}
          savedValue={savedValue}
        />
      )}
    />
  );
};
