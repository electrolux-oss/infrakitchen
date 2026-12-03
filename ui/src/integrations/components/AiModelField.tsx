import { useState } from "react";

import { Control, Controller, useWatch } from "react-hook-form";

import { AiModelOption } from "../../ai_chat/types";
import { useConfig } from "../../common/context";
import { Autocomplete } from "../../ui";
import { INTEGRATION_AI_MODELS_MUTATION } from "../graphql/mutations";

interface AiModelFieldProps {
  control: Control<any>;
  provider: string;
  /** Configuration key of the model, e.g. `gemini_model`. */
  modelKey: string;
  /**
   * Configuration keys the list depends on. The first must be filled to list
   * models (e.g. the API key); the list is asked for again when any changes.
   */
  listingKeys: string[];
  /** What to fill in first, e.g. "the API key". */
  listingNeeds?: string;
  defaultModel: string;
  /** False when a blank model is allowed. */
  required?: boolean;
  hint: string;
  error?: string;
  readonly: boolean;
  /** Set when editing: a masked API key is then read from the saved integration. */
  integrationId?: string;
}

interface Listing {
  key: string;
  models: AiModelOption[];
  error: string | null;
}

/**
 * Model of an AI integration: pick one the credentials can use, or type any model ID.
 * The list is asked for when the field is opened, and again after the credentials change.
 */
export const AiModelField = ({
  control,
  provider,
  modelKey,
  listingKeys,
  listingNeeds = "the API key",
  defaultModel,
  required = true,
  hint,
  error,
  readonly,
  integrationId,
}: AiModelFieldProps) => {
  const { ikApi } = useConfig();
  const configuration = useWatch({ control, name: "configuration" }) as
    Record<string, unknown> | undefined;
  const values = listingKeys.map((key) => String(configuration?.[key] ?? ""));
  const canList = !!values[0];
  const listingKey = JSON.stringify(values);
  const [listing, setListing] = useState<Listing | null>(null);
  const [loading, setLoading] = useState(false);
  // typing filters the list; opening it shows every model
  const [searching, setSearching] = useState(false);

  const current = listing?.key === listingKey ? listing : null;

  const loadModels = async () => {
    if (readonly || !canList || loading || current) return;
    setLoading(true);
    try {
      const response = await ikApi.graphqlRequest<{
        integrationAiModels: AiModelOption[];
      }>(INTEGRATION_AI_MODELS_MUTATION, {
        input: {
          integrationProvider: provider,
          configuration: { ...configuration },
          integrationId: integrationId ?? null,
        },
      });
      setListing({
        key: listingKey,
        models: response.integrationAiModels,
        error: null,
      });
    } catch (reason) {
      setListing({
        key: listingKey,
        models: [],
        error: reason instanceof Error ? reason.message : String(reason),
      });
    } finally {
      setLoading(false);
    }
  };

  const models = current?.models ?? [];
  const names = new Map(models.map((model) => [model.id, model.displayName]));

  const helperText =
    error ||
    (current?.error
      ? `Could not list models: ${current.error}`
      : !canList && !readonly
        ? `${hint}. Enter ${listingNeeds} to pick from the available models`
        : hint);

  return (
    <Controller
      name={`configuration.${modelKey}`}
      control={control}
      defaultValue={defaultModel}
      rules={required ? { required: "Model is required" } : undefined}
      render={({ field }) => (
        // the list is asked for when the user goes to pick a model
        <div onFocus={() => void loadModels()}>
          <Autocomplete<string, false, true>
            freeSolo
            options={models.map((model) => model.id)}
            value={searching ? null : field.value || null}
            inputValue={field.value ?? ""}
            onInputChange={(_event, text, reason) => {
              if (reason === "reset") return;
              setSearching(reason === "input" && text !== "");
              field.onChange(text);
            }}
            onChange={(_event, picked) => {
              setSearching(false);
              field.onChange(picked ?? "");
            }}
            renderOption={(id) => (
              <div className="flex flex-col">
                <span>{names.get(id) || id}</span>
                {names.get(id) ? (
                  <span className="text-caption text-fg-muted">{id}</span>
                ) : null}
              </div>
            )}
            loading={loading}
            inputRef={field.ref}
            onBlur={() => {
              setSearching(false);
              field.onBlur();
            }}
            label="Model"
            helperText={helperText}
            error={!!error}
            required={required}
            readOnly={readonly}
            fullWidth
            margin="normal"
            name={field.name}
          />
        </div>
      )}
    />
  );
};
