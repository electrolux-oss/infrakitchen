import { JsonEditorField } from "../../../common/components/code/JsonEditorField";
import {
  FormControlLabel,
  Switch,
  FormHelperText,
  FormControl,
  MenuItem,
  Select,
  TextField,
} from "../../../ui";
import { ResourceVariableSchema } from "../../types";

export const ResourceVariableInput = (props: {
  variable: ResourceVariableSchema;
  field: any;
  fieldState: any;
  isDisabled?: boolean;
}) => {
  const { variable, field, fieldState, isDisabled = false } = props;

  switch (variable.type) {
    case "string":
      if (variable.options.length > 0) {
        return (
          <FormControl
            fullWidth
            margin="normal"
            error={!!fieldState.error}
            disabled={isDisabled}
          >
            <Select
              {...field}
              value={field.value ?? ""}
              label="Value"
              variant="outlined"
              onChange={(e) => field.onChange(e.target.value)}
            >
              {variable.options.map((option: string) => (
                <MenuItem key={option} value={option}>
                  {option}
                </MenuItem>
              ))}
            </Select>
            <FormHelperText>{fieldState.error?.message}</FormHelperText>
          </FormControl>
        );
      } else {
        return (
          <TextField
            {...field}
            required={variable.required}
            value={field.value ?? ""}
            label="Value"
            fullWidth
            margin="normal"
            disabled={isDisabled}
            error={!!fieldState.error}
            helperText={fieldState.error?.message}
          />
        );
      }

    case "number":
      return (
        <TextField
          {...field}
          required={variable.required}
          value={
            field.value === null || field.value === undefined
              ? ""
              : Number(field.value)
          }
          label="Value"
          disabled={isDisabled}
          onChange={(e) => {
            const val = e.target.value;
            field.onChange(val === "" ? undefined : Number(val));
          }}
          type="number"
          fullWidth
          margin="normal"
          error={!!fieldState.error}
          helperText={fieldState.error?.message}
        />
      );

    case "boolean":
      return (
        <FormControl
          fullWidth
          margin="normal"
          disabled={isDisabled}
          error={!!fieldState.error?.message}
        >
          <FormControlLabel
            control={
              <Switch
                checked={field.value ?? false}
                onChange={(e) => field.onChange(e.target.checked)}
              />
            }
            label={field.value ? "On" : "Off"}
          />
        </FormControl>
      );

    default:
      return (
        <JsonEditorField
          label="Value"
          value={field.value}
          onChange={field.onChange}
          readOnly={isDisabled}
          invalid={!!fieldState.error}
        />
      );
  }
};
