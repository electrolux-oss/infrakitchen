import { MenuItem, TextField } from "../../ui";
import { AiModelOption } from "../types";

// MenuItem values must be non-empty to show as selected
const DEFAULT_VALUE = "__default__";

interface ChatModelPickerProps {
  models: AiModelOption[];
  loading: boolean;
  error: string | null;
  /** "" is the integration's default model. */
  value: string;
  onChange: (model: string) => void;
  disabled?: boolean;
}

/** Model for the next message; the conversation keeps it. */
export const ChatModelPicker = ({
  models,
  loading,
  error,
  value,
  onChange,
  disabled,
}: ChatModelPickerProps) => {
  // a model the list does not have (listing failed, or it was typed in the integration) stays pickable
  const options =
    value && !models.some((model) => model.id === value)
      ? [{ id: value, displayName: null }, ...models]
      : models;

  return (
    <div className="w-60" title={error ?? undefined}>
      <TextField
        select
        size="small"
        fullWidth
        aria-label="Model"
        value={value || DEFAULT_VALUE}
        onChange={(event) =>
          onChange(
            event.target.value === DEFAULT_VALUE ? "" : event.target.value,
          )
        }
        disabled={disabled}
      >
        <MenuItem value={DEFAULT_VALUE}>Integration default model</MenuItem>
        {options.map((model) => (
          <MenuItem key={model.id} value={model.id}>
            {model.displayName || model.id}
          </MenuItem>
        ))}
        {loading ? (
          <MenuItem value="__loading__" disabled>
            Loading models…
          </MenuItem>
        ) : null}
        {error ? (
          <MenuItem value="__error__" disabled>
            Could not list models
          </MenuItem>
        ) : null}
      </TextField>
    </div>
  );
};
