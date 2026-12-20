import { useCallback, useEffect, useState } from "react";

import { useConfig } from "../../common";
import { BaseCard } from "../../common/components/cards/BaseCard";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, TextField } from "../../ui";
import {
  AI_ASSIST_SETTINGS_QUERY,
  UPDATE_AI_ASSIST_SETTINGS_MUTATION,
} from "../graphql";

type LimitKey =
  | "maxToolIterations"
  | "turnTimeoutSeconds"
  | "toolTimeoutSeconds"
  | "maxToolResultChars"
  | "maxTokens"
  | "maxParallelToolCalls"
  | "maxActiveTurnsPerUser"
  | "maxInputChars"
  | "turnLeaseSeconds"
  | "heartbeatSeconds"
  | "streamFlushMs"
  | "maxJsonRetries";

type Limits = Record<LimitKey, number>;

interface AiAssistSettings extends Limits {
  instructions: string;
  instructionsCustomized: boolean;
  defaultInstructions: string;
}

interface LimitField {
  key: LimitKey;
  label: string;
  // the same bounds as the server
  min: number;
  max: number;
  help: string;
}

const LIMIT_GROUPS: { title: string; fields: LimitField[] }[] = [
  {
    title: "Responses",
    fields: [
      {
        key: "maxToolIterations",
        label: "Model calls per response",
        min: 1,
        max: 100,
        help: "A response that needs more calls stops and says so.",
      },
      {
        key: "turnTimeoutSeconds",
        label: "Response timeout (seconds)",
        min: 60,
        max: 3600,
        help: "A response running longer is stopped.",
      },
      {
        key: "maxTokens",
        label: "Output tokens per model call",
        min: 1024,
        max: 128000,
        help: "Most tokens the model may write in one call.",
      },
      {
        key: "maxInputChars",
        label: "Longest message (characters)",
        min: 1000,
        max: 200000,
        help: "Longer user messages are rejected.",
      },
      {
        key: "maxActiveTurnsPerUser",
        label: "Responses per user at once",
        min: 1,
        max: 20,
        help: "Across all of a user's conversations.",
      },
    ],
  },
  {
    title: "Tools",
    fields: [
      {
        key: "toolTimeoutSeconds",
        label: "Tool call timeout (seconds)",
        min: 5,
        max: 1800,
        help: "Time limit of one tool call; at most the response timeout.",
      },
      {
        key: "maxToolResultChars",
        label: "Longest tool result (characters)",
        min: 1000,
        max: 200000,
        help: "Longer results are cut, and the model is told to narrow its query.",
      },
      {
        key: "maxParallelToolCalls",
        label: "Tool calls at the same time",
        min: 1,
        max: 16,
        help: "Per response.",
      },
    ],
  },
  {
    title: "Advanced",
    fields: [
      {
        key: "turnLeaseSeconds",
        label: "Response lease (seconds)",
        min: 30,
        max: 600,
        help: "A running response that has not reported for this long is marked interrupted. At least 3 heartbeats.",
      },
      {
        key: "heartbeatSeconds",
        label: "Heartbeat interval (seconds)",
        min: 5,
        max: 120,
        help: "How often a running response reports.",
      },
      {
        key: "streamFlushMs",
        label: "Stream batching (milliseconds)",
        min: 20,
        max: 2000,
        help: "Streamed text is sent to the browser this often.",
      },
      {
        key: "maxJsonRetries",
        label: "Retries of unreadable tool calls",
        min: 0,
        max: 5,
        help: "When the model writes a tool call that cannot be read.",
      },
    ],
  },
];

const LIMIT_FIELDS = LIMIT_GROUPS.flatMap((group) => group.fields);

// the same as the server
const MAX_INSTRUCTIONS_LENGTH = 20000;
const HEARTBEATS_PER_LEASE = 3;

type LimitDrafts = Record<LimitKey, string>;

// an empty field is not a number, so it never passes as 0
const toNumber = (text: string | undefined) =>
  text === undefined || text.trim() === "" ? Number.NaN : Number(text);

const toDrafts = (settings: Limits): LimitDrafts =>
  Object.fromEntries(
    LIMIT_FIELDS.map((field) => [field.key, String(settings[field.key])]),
  ) as LimitDrafts;

const pickLimits = (settings: Limits): Limits =>
  Object.fromEntries(
    LIMIT_FIELDS.map((field) => [field.key, settings[field.key]]),
  ) as Limits;

/** The error of each field that is not valid, alone or with the fields it depends on. */
const limitErrors = (
  values: Record<LimitKey, number>,
): Partial<Record<LimitKey, string>> => {
  const errors: Partial<Record<LimitKey, string>> = {};
  for (const field of LIMIT_FIELDS) {
    const value = values[field.key];
    if (!Number.isInteger(value) || value < field.min || value > field.max) {
      errors[field.key] =
        `Enter a whole number from ${field.min} to ${field.max}.`;
    }
  }
  if (
    !errors.toolTimeoutSeconds &&
    !errors.turnTimeoutSeconds &&
    values.toolTimeoutSeconds > values.turnTimeoutSeconds
  ) {
    errors.toolTimeoutSeconds =
      "The tool timeout cannot be longer than the response timeout.";
  }
  if (
    !errors.turnLeaseSeconds &&
    !errors.heartbeatSeconds &&
    values.turnLeaseSeconds < HEARTBEATS_PER_LEASE * values.heartbeatSeconds
  ) {
    errors.turnLeaseSeconds = `Use at least ${HEARTBEATS_PER_LEASE} times the heartbeat interval (${HEARTBEATS_PER_LEASE * values.heartbeatSeconds}).`;
  }
  return errors;
};

export const AiAssistSettingsSection = () => {
  const { ikApi } = useConfig();
  const [saved, setSaved] = useState<AiAssistSettings | null>(null);
  const [instructions, setInstructions] = useState("");
  const [limits, setLimits] = useState<LimitDrafts | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const apply = useCallback((settings: AiAssistSettings) => {
    setSaved(settings);
    setInstructions(settings.instructions);
    setLimits(toDrafts(settings));
  }, []);

  useEffect(() => {
    const load = async () => {
      try {
        const result = await ikApi.graphqlRequest<{
          aiAssistSettings: AiAssistSettings;
        }>(AI_ASSIST_SETTINGS_QUERY);
        apply(result.aiAssistSettings);
      } catch (error: any) {
        notifyError(error);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [ikApi, apply]);

  const save = async (
    input: Limits & { instructions: string | null },
    message: string,
  ) => {
    try {
      setSaving(true);
      const result = await ikApi.graphqlRequest<{
        updateAiAssistSettings: AiAssistSettings;
      }>(UPDATE_AI_ASSIST_SETTINGS_MUTATION, { input });
      apply(result.updateAiAssistSettings);
      notify(message, "success");
    } catch (error: any) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  const busy = loading || saving || saved === null;
  const defaultInstructions = saved?.defaultInstructions ?? "";
  // the instructions as the server stores them: null follows the built-in ones
  const instructionsToSave = (text: string) => {
    const trimmed = text.trim();
    return trimmed === "" || trimmed === defaultInstructions ? null : trimmed;
  };
  const savedInstructions = saved?.instructionsCustomized
    ? saved.instructions
    : null;

  // --- instructions ---
  const instructionsLength = instructions.trim().length;
  const instructionsValid = instructionsLength <= MAX_INSTRUCTIONS_LENGTH;
  const instructionsChanged =
    saved !== null && instructions !== saved.instructions;
  const usingDefault = instructions.trim() === defaultInstructions;

  // --- limits ---
  const limitValues = Object.fromEntries(
    LIMIT_FIELDS.map((field) => [field.key, toNumber(limits?.[field.key])]),
  ) as Limits;
  const errors = limitErrors(limitValues);
  const limitsValid = Object.keys(errors).length === 0;
  const limitsChanged =
    saved !== null &&
    LIMIT_FIELDS.some((field) => limitValues[field.key] !== saved[field.key]);

  return (
    <>
      <BaseCard
        name="Instructions"
        description="What the model is told before every conversation. The built-in instructions keep AI Assist to InfraKitchen and the infrastructure it manages, and tell the model how to use tool results safely. Changes apply to responses that start after you save."
        chip={saved?.instructionsCustomized ? "Custom" : "Default"}
        chipColor={saved?.instructionsCustomized ? "warning" : "info"}
        className="mt-8"
        actions={
          <div className="flex gap-2">
            <Button
              variant="outlined"
              size="medium"
              onClick={() => setInstructions(defaultInstructions)}
              disabled={busy || usingDefault}
            >
              Use default
            </Button>
            <Button
              variant="outlined"
              size="medium"
              onClick={() => saved && setInstructions(saved.instructions)}
              disabled={busy || !instructionsChanged}
            >
              Reset
            </Button>
            <Button
              variant="contained"
              size="medium"
              onClick={() =>
                saved &&
                save(
                  {
                    ...pickLimits(saved),
                    instructions: instructionsToSave(instructions),
                  },
                  "AI Assist instructions updated successfully",
                )
              }
              disabled={busy || !instructionsChanged || !instructionsValid}
            >
              {saving ? "Saving…" : "Save"}
            </Button>
          </div>
        }
      >
        <div className="col-span-full flex flex-col gap-3">
          <TextField
            label="Instructions"
            value={instructions}
            multiline
            minRows={12}
            maxRows={30}
            disabled={busy}
            error={!instructionsValid}
            helperText={
              instructionsValid
                ? `${instructionsLength}/${MAX_INSTRUCTIONS_LENGTH} characters. Leave empty to use the built-in instructions.`
                : `Use at most ${MAX_INSTRUCTIONS_LENGTH} characters.`
            }
            onChange={(event) => setInstructions(event.target.value)}
          />
          <span className="block text-caption text-fg-muted">
            A description of InfraKitchen and its tools is always added after
            these instructions. If you edit them, keep the scope and safety
            rules unless you mean to change what AI Assist agrees to do.
            Instructions guide the model but do not enforce anything: limit what
            it can do with permissions and the MCP settings.
          </span>
        </div>
      </BaseCard>

      <BaseCard
        name="Limits"
        description="How long and how much AI Assist responses may run. Changes apply to responses that start after you save."
        className="mt-8"
        actions={
          <div className="flex gap-2">
            <Button
              variant="outlined"
              size="medium"
              onClick={() => saved && setLimits(toDrafts(saved))}
              disabled={busy || !limitsChanged}
            >
              Reset
            </Button>
            <Button
              variant="contained"
              size="medium"
              onClick={() =>
                save(
                  { ...limitValues, instructions: savedInstructions },
                  "AI Assist limits updated successfully",
                )
              }
              disabled={busy || !limitsChanged || !limitsValid}
            >
              {saving ? "Saving…" : "Save"}
            </Button>
          </div>
        }
      >
        {/* Spans BaseCard's two-column grid; as many groups per row as fit at 18rem or wider */}
        <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-4 md:col-span-2">
          {LIMIT_GROUPS.map((group) => (
            <section
              key={group.title}
              className="flex flex-col gap-6 rounded-surface border border-divider bg-paper p-4"
              aria-label={`${group.title} limits`}
            >
              <h6 className="m-0 border-b border-divider pb-2 text-subtitle2 text-fg">
                {group.title}
              </h6>
              {group.fields.map((field) => (
                <TextField
                  key={field.key}
                  label={field.label}
                  type="number"
                  value={limits?.[field.key] ?? ""}
                  disabled={busy}
                  error={!!errors[field.key]}
                  helperText={errors[field.key] ?? field.help}
                  inputProps={{ min: field.min, max: field.max, step: 1 }}
                  onChange={(event) =>
                    setLimits(
                      (current) =>
                        current && {
                          ...current,
                          [field.key]: event.target.value,
                        },
                    )
                  }
                />
              ))}
            </section>
          ))}
        </div>
      </BaseCard>
    </>
  );
};
