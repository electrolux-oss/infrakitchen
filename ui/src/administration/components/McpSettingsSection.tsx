import { useCallback, useEffect, useMemo, useState } from "react";

import { useConfig } from "../../common";
import { BaseCard } from "../../common/components/cards/BaseCard";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, Switch, Tooltip } from "../../ui";
import { Label } from "../../ui/Label";
import { MCP_SETTINGS_QUERY, UPDATE_MCP_SETTINGS_MUTATION } from "../graphql";

interface McpOption {
  key: string;
  group: string;
  label: string;
  kind: "tool" | "action";
  destructive: boolean;
  enabled: boolean;
}

// groups agents rely on to work out what to do, keyed by the group names the server sends
const ESSENTIAL_GROUP_NOTES: Record<string, string> = {
  "Read & discovery":
    "Essential for agents: they use these to look up the schema and find entities before they can create, update or run anything. Keep them on.",
  Documentation:
    "Essential for agents: they read the docs to learn how InfraKitchen works and how to use the other tools. Keep them on.",
};

const toEnabledMap = (options: McpOption[]): Record<string, boolean> =>
  Object.fromEntries(options.map((option) => [option.key, option.enabled]));

export const McpSettingsSection = () => {
  const { ikApi } = useConfig();
  const [options, setOptions] = useState<McpOption[]>([]);
  const [enabled, setEnabled] = useState<Record<string, boolean>>({});
  // only the first load locks the switches; a save locks just Save and Reset
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const apply = useCallback((saved: McpOption[]) => {
    setOptions(saved);
    setEnabled(toEnabledMap(saved));
  }, []);

  useEffect(() => {
    const load = async () => {
      try {
        const result = await ikApi.graphqlRequest<{
          mcpSettings: McpOption[];
        }>(MCP_SETTINGS_QUERY);
        apply(result.mcpSettings);
      } catch (error: any) {
        notifyError(error);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [ikApi, apply]);

  // the server sends the options in display order, grouped
  const groups = useMemo(() => {
    const byGroup = new Map<string, McpOption[]>();
    for (const option of options) {
      byGroup.set(option.group, [...(byGroup.get(option.group) ?? []), option]);
    }
    return [...byGroup.entries()];
  }, [options]);

  const changed = options.some(
    (option) => enabled[option.key] !== option.enabled,
  );

  const setOptionsEnabled = (keys: string[], value: boolean) =>
    setEnabled((current) => ({
      ...current,
      ...Object.fromEntries(keys.map((key) => [key, value])),
    }));

  const handleSave = async () => {
    try {
      setSaving(true);
      // only the switches the admin flipped: options this page does not know about keep their state
      const changes = options
        .filter((option) => enabled[option.key] !== option.enabled)
        .map((option) => ({ key: option.key, enabled: !!enabled[option.key] }));
      const result = await ikApi.graphqlRequest<{
        updateMcpSettings: McpOption[];
      }>(UPDATE_MCP_SETTINGS_MUTATION, { changes });
      apply(result.updateMcpSettings);
      notify("MCP settings updated successfully", "success");
    } catch (error: any) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <BaseCard
      name="MCP"
      description="Choose what AI agents may do, through MCP and in AI Assist. Calls to disabled tools and actions are rejected, starting with the next call after you save, and AI Assist stops offering them to the model. The limits apply to MCP clients while the MCP feature flag is on, and to AI Assist whenever it is on. They never grant more than the user or token allows."
      className="mt-8"
      actions={
        <div className="flex gap-2">
          <Button
            variant="outlined"
            size="medium"
            onClick={() => setEnabled(toEnabledMap(options))}
            disabled={loading || saving || !changed}
          >
            Reset
          </Button>
          <Button
            variant="contained"
            size="medium"
            onClick={handleSave}
            disabled={loading || saving || !changed}
          >
            {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      }
    >
      {/* Spans BaseCard's two-column grid; as many groups per row as fit at 18rem or wider */}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-4 md:col-span-2">
        {groups.map(([group, groupOptions]) => {
          const allowed = groupOptions.filter((option) => enabled[option.key]);
          // the group switch never turns destructive options on or off: each needs its own deliberate click
          const safeOptions = groupOptions.filter(
            (option) => !option.destructive,
          );
          const essentialNote = ESSENTIAL_GROUP_NOTES[group];
          return (
            <section
              key={group}
              className="rounded-surface border border-divider bg-paper p-3"
              aria-label={`${group} MCP options`}
            >
              <div className="flex items-center justify-between gap-4 border-b border-divider pb-2">
                <div className="min-w-0">
                  <h6 className="m-0 text-subtitle2 text-fg">{group}</h6>
                  <span className="text-caption text-fg-muted">
                    {allowed.length} of {groupOptions.length} allowed
                  </span>
                </div>
                <Tooltip title="Switches every option in this group except the destructive ones.">
                  <Switch
                    checked={safeOptions.every((option) => enabled[option.key])}
                    disabled={loading || saving}
                    onChange={(_event, checked) =>
                      setOptionsEnabled(
                        safeOptions.map((option) => option.key),
                        checked,
                      )
                    }
                    inputProps={{
                      "aria-label": `Allow all non-destructive ${group} options`,
                    }}
                  />
                </Tooltip>
              </div>
              {essentialNote && (
                <p className="m-0 border-b border-divider py-2 text-caption text-fg-muted">
                  {essentialNote}
                </p>
              )}
              <div className="divide-y divide-divider">
                {groupOptions.map((option) => (
                  <div
                    key={option.key}
                    className="flex items-center justify-between gap-4 py-1.5"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="text-body2 text-fg">{option.label}</span>
                      {option.kind === "tool" && (
                        <code className="truncate text-caption text-fg-muted">
                          {option.key}
                        </code>
                      )}
                      {option.destructive && (
                        <Tooltip title="Off until an admin turns it on: it destroys infrastructure or permanently deletes records.">
                          <Label
                            label="Destructive"
                            tone="error"
                            size="small"
                          />
                        </Tooltip>
                      )}
                    </div>
                    <Switch
                      checked={!!enabled[option.key]}
                      disabled={loading || saving}
                      onChange={(_event, checked) =>
                        setOptionsEnabled([option.key], checked)
                      }
                      inputProps={{
                        "aria-label": `Allow ${group} ${option.label} through MCP`,
                      }}
                    />
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>
    </BaseCard>
  );
};
