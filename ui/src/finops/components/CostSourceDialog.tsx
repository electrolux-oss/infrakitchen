import { useEffect, useMemo, useState } from "react";

import { useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { notifyError } from "../../common/hooks/useNotification";
import { HeroChevronDownIcon } from "../../icons";
import {
  Alert,
  Button,
  Collapse,
  FormControlLabel,
  MenuItem,
  Switch,
  TextField,
} from "../../ui";
import { cn } from "../../utils/cn";
import {
  COST_PROVIDERS,
  DEFAULT_BACKFILL_MONTHS,
  FALLBACK_BACKFILL_MONTHS,
  providerName,
} from "../constants";
import { CLOUD_INTEGRATIONS_QUERY } from "../graphql";
import { CloudIntegrationOption, CostSource } from "../types";

export interface CostSourceFormValues {
  integrationId: string;
  enabled: boolean;
  settings: Record<string, any>;
  accountInclude: string[];
  accountExclude: string[];
  backfillMonths: number | null;
}

function SwitchField({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  hint?: string;
}) {
  return (
    <div className="flex flex-col gap-1">
      <FormControlLabel
        className="ml-0"
        control={
          <Switch
            checked={checked}
            onChange={(event) => onChange(event.target.checked)}
          />
        }
        label={label}
      />
      {hint ? (
        <p className="m-0 pl-2 text-caption text-fg-muted">{hint}</p>
      ) : null}
    </div>
  );
}

const splitPatterns = (value: string) =>
  value
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);

interface SettingsProps {
  settings: Record<string, any>;
  onChange: (settings: Record<string, any>) => void;
}

/** Cost Explorer record types left out by default, see the server's AwsCostSettings. */
const AWS_CREDIT_RECORD_TYPES = ["Credit", "Refund"];

function AwsSettings({ settings, onChange }: SettingsProps) {
  const excluded: string[] =
    settings.exclude_record_types ?? AWS_CREDIT_RECORD_TYPES;
  const includeCredits = !excluded.some((type) =>
    AWS_CREDIT_RECORD_TYPES.includes(type),
  );
  return (
    <>
      <TextField
        select
        label="Scope"
        size="small"
        value={settings.scope ?? "account"}
        onChange={(event) =>
          onChange({ ...settings, scope: event.target.value })
        }
        helperText="Use Organization for the management (payer) account to report every linked account."
      >
        <MenuItem value="account">This account only</MenuItem>
        <MenuItem value="organization">
          Organization (all linked accounts)
        </MenuItem>
      </TextField>
      <SwitchField
        checked={includeCredits}
        onChange={(checked) =>
          onChange({
            ...settings,
            exclude_record_types: checked
              ? excluded.filter(
                  (type) => !AWS_CREDIT_RECORD_TYPES.includes(type),
                )
              : [...new Set([...excluded, ...AWS_CREDIT_RECORD_TYPES])],
          })
        }
        label="Include credits and refunds"
        hint="Credits and refunds lower the cost. Turn off to see the cost before them."
      />
    </>
  );
}

function AzureSettings({ settings, onChange }: SettingsProps) {
  // kept as typed, the list is parsed on every change
  const [text, setText] = useState(
    (settings.subscription_ids ?? []).join("\n"),
  );
  return (
    <TextField
      label="Subscription IDs"
      size="small"
      multiline
      minRows={2}
      value={text}
      onChange={(event) => {
        setText(event.target.value);
        onChange({
          ...settings,
          subscription_ids: splitPatterns(event.target.value),
        });
      }}
      helperText="One per line. Empty reports the integration's own subscription."
    />
  );
}

function DatadogSettings({ settings, onChange }: SettingsProps) {
  return (
    <TextField
      select
      label="Organizations"
      size="small"
      value={settings.view ?? "summary"}
      onChange={(event) => onChange({ ...settings, view: event.target.value })}
    >
      <MenuItem value="summary">Parent organization total</MenuItem>
      <MenuItem value="sub-org">Each sub-organization</MenuItem>
    </TextField>
  );
}

function MongoAtlasSettings({ settings, onChange }: SettingsProps) {
  return (
    <SwitchField
      checked={!!settings.include_credits}
      onChange={(checked) =>
        onChange({ ...settings, include_credits: checked })
      }
      label="Include credits"
      hint="Credits lower the cost. Turn on to see the cost after them."
    />
  );
}

function GcpSettings({ settings, onChange }: SettingsProps) {
  const field = (name: string, label: string) => (
    <TextField
      label={label}
      size="small"
      value={settings[name] ?? ""}
      onChange={(event) =>
        onChange({ ...settings, [name]: event.target.value })
      }
    />
  );
  return (
    <>
      {field("billing_project_id", "Billing export project")}
      {field("dataset_id", "BigQuery dataset")}
      {field("table_id", "BigQuery table")}
      {field("location", "Dataset location (optional, e.g. EU)")}
    </>
  );
}

export function CostSourceDialog({
  open,
  source,
  existingIntegrationIds,
  onClose,
  onSubmit,
}: {
  open: boolean;
  /** Edits this source, creates a new one when null. */
  source: CostSource | null;
  existingIntegrationIds: string[];
  onClose: () => void;
  onSubmit: (values: CostSourceFormValues) => Promise<void>;
}) {
  const { ikApi } = useConfig();
  const [integrations, setIntegrations] = useState<CloudIntegrationOption[]>(
    [],
  );
  const [integrationId, setIntegrationId] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [settings, setSettings] = useState<Record<string, any>>({});
  const [include, setInclude] = useState("");
  const [exclude, setExclude] = useState("");
  const [backfill, setBackfill] = useState("");
  const [saving, setSaving] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    setIntegrationId(source?.integrationId ?? "");
    setEnabled(source?.enabled ?? true);
    setSettings(source?.settings ?? {});
    setInclude((source?.accountInclude ?? []).join("\n"));
    setExclude((source?.accountExclude ?? []).join("\n"));
    setBackfill(source?.backfillMonths ? String(source.backfillMonths) : "");
    setAdvancedOpen(
      !!source?.accountInclude?.length || !!source?.accountExclude?.length,
    );
  }, [open, source]);

  useEffect(() => {
    if (!open || source) return;
    ikApi
      .graphqlRequest<{ integrations: CloudIntegrationOption[] }>(
        CLOUD_INTEGRATIONS_QUERY,
        {
          filter: {
            integration_type: "cloud",
            integration_provider: COST_PROVIDERS.map((p) => p.slug),
          },
        },
      )
      .then((response) => setIntegrations(response.integrations))
      .catch(notifyError);
  }, [ikApi, open, source]);

  const available = useMemo(
    () =>
      integrations.filter(
        (integration) => !existingIntegrationIds.includes(integration.id),
      ),
    [integrations, existingIntegrationIds],
  );

  const provider = source
    ? source.provider
    : (integrations.find((i) => i.id === integrationId)?.integrationProvider ??
      "");

  const resyncNeeded =
    !!source?.lastSuccessAt &&
    (JSON.stringify(settings) !== JSON.stringify(source.settings ?? {}) ||
      JSON.stringify(splitPatterns(include)) !==
        JSON.stringify(source.accountInclude ?? []) ||
      JSON.stringify(splitPatterns(exclude)) !==
        JSON.stringify(source.accountExclude ?? []) ||
      (backfill ? Number(backfill) : null) !== (source.backfillMonths ?? null));

  const submit = async () => {
    setSaving(true);
    try {
      await onSubmit({
        integrationId,
        enabled,
        settings,
        accountInclude: splitPatterns(include),
        accountExclude: splitPatterns(exclude),
        backfillMonths: backfill ? Number(backfill) : null,
      });
    } catch (error) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={source ? "Edit cost source" : "Add cost source"}
      content={
        <div className="flex flex-col gap-6 pt-2">
          {source ? (
            <TextField
              label="Integration"
              size="small"
              value={`${source.integration?.name ?? source.integrationId} (${providerName(source.provider)})`}
              disabled
            />
          ) : (
            <TextField
              select
              label="Cloud integration"
              size="small"
              required
              value={integrationId}
              onChange={(event) => {
                setIntegrationId(event.target.value);
                setSettings({});
              }}
              helperText={
                available.length === 0
                  ? "Every supported cloud integration is already a cost source."
                  : "Costs are fetched with this integration's credentials."
              }
            >
              {available.map((integration) => (
                <MenuItem key={integration.id} value={integration.id}>
                  {integration.name} (
                  {providerName(integration.integrationProvider)})
                </MenuItem>
              ))}
            </TextField>
          )}

          {provider === "aws" ? (
            <AwsSettings settings={settings} onChange={setSettings} />
          ) : null}
          {provider === "azurerm" ? (
            // remounted per source, so its text starts from that source's settings
            <AzureSettings
              key={source?.id ?? integrationId}
              settings={settings}
              onChange={setSettings}
            />
          ) : null}
          {provider === "gcp" ? (
            <GcpSettings settings={settings} onChange={setSettings} />
          ) : null}
          {provider === "datadog" ? (
            <DatadogSettings settings={settings} onChange={setSettings} />
          ) : null}
          {provider === "mongodb_atlas" ? (
            <MongoAtlasSettings settings={settings} onChange={setSettings} />
          ) : null}

          <div>
            <div>
              <Button
                variant="text"
                size="small"
                className="-ml-2"
                aria-expanded={advancedOpen}
                startIcon={
                  <HeroChevronDownIcon
                    className={cn(
                      "size-4 transition-transform duration-150",
                      !advancedOpen && "-rotate-90",
                    )}
                  />
                }
                onClick={() => setAdvancedOpen((value) => !value)}
              >
                Advanced
              </Button>
            </div>
            <Collapse in={advancedOpen} unmountOnExit>
              <div className="-mx-1 flex flex-col gap-6 px-1 pt-4">
                <TextField
                  label="Include accounts"
                  size="small"
                  multiline
                  minRows={2}
                  value={include}
                  onChange={(event) => setInclude(event.target.value)}
                  helperText="Only needed when the integration covers several accounts, such as an AWS organisation. Regular expressions matched against account ids and names, one per line. Empty includes every account."
                />
                <TextField
                  label="Exclude accounts"
                  size="small"
                  multiline
                  minRows={2}
                  value={exclude}
                  onChange={(event) => setExclude(event.target.value)}
                />
              </div>
            </Collapse>
          </div>
          <div className="flex flex-col gap-1">
            <div className="flex items-end gap-2">
              <TextField
                label="History to fetch"
                size="small"
                type="number"
                className="w-32"
                value={backfill}
                onChange={(event) => setBackfill(event.target.value)}
                placeholder={String(
                  DEFAULT_BACKFILL_MONTHS[provider] ?? FALLBACK_BACKFILL_MONTHS,
                )}
                inputProps={{ min: 1, max: 36 }}
              />
              <span className="pb-2 text-body2 text-fg-muted">months</span>
            </div>
            <p className="m-0 pl-2 text-caption text-fg-muted">
              How far back the first sync and the backfill period option go.
            </p>
          </div>
          <SwitchField
            checked={enabled}
            onChange={setEnabled}
            label="Enabled"
            hint="Turn off to stop syncing. Existing costs are kept."
          />
          {resyncNeeded ? (
            <Alert severity="warning">
              Changing the settings, the account filters or the history to fetch
              syncs the whole history again when you save.
            </Alert>
          ) : null}
        </div>
      }
      actions={
        <>
          <Button
            variant="contained"
            onClick={submit}
            loading={saving}
            disabled={!source && !integrationId}
          >
            {source ? "Save" : "Add"}
          </Button>
        </>
      }
    />
  );
}
