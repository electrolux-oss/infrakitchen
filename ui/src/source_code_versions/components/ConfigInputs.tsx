import { JsonEditorField } from "../../common/components/code/JsonEditorField";
import { Switch, TextField } from "../../ui";
import { cn } from "../../utils/cn";

export const DefaultValueInput = (props: {
  config_type: string;
  field: any;
  error?: boolean;
  helperText?: string;
}) => {
  const { config_type, field, error, helperText } = props;

  switch (config_type) {
    case "string":
      return (
        <TextField
          {...field}
          value={field.value ?? ""}
          label="Default value"
          fullWidth
          margin="normal"
          error={error}
          helperText={helperText}
        />
      );

    case "number":
      return (
        <TextField
          {...field}
          value={
            field.value === null || field.value === undefined
              ? ""
              : Number(field.value)
          }
          label="Default value"
          type="number"
          fullWidth
          margin="normal"
          error={error}
          helperText={helperText}
        />
      );

    case "boolean":
      return (
        <div className="mt-4 mb-2">
          <div className="flex items-center gap-2">
            <p
              className={cn(
                "m-0 text-body2",
                !field.value ? "text-primary" : "text-fg-muted",
              )}
            >
              Disabled
            </p>
            <Switch
              checked={field.value ?? false}
              onChange={(e) => field.onChange(e.target.checked)}
              inputProps={{
                "aria-label":
                  "Toggle default boolean value between disabled and enabled",
              }}
            />
            <p
              className={cn(
                "m-0 text-body2",
                field.value ? "text-primary" : "text-fg-muted",
              )}
            >
              Enabled
            </p>
          </div>
        </div>
      );
    case "object":
      return (
        <JsonEditorField
          label="Default"
          value={field.value}
          onChange={field.onChange}
        />
      );
    case "array[string]":
      return (
        <JsonEditorField
          label="Default"
          value={field.value}
          onChange={field.onChange}
        />
      );
    case "array[object]":
      return (
        <JsonEditorField
          label="Default"
          value={field.value}
          onChange={field.onChange}
        />
      );
    default:
      return (
        <TextField
          {...field}
          label="Default"
          fullWidth
          margin="normal"
          error={error}
          helperText={helperText}
        />
      );
  }
};
