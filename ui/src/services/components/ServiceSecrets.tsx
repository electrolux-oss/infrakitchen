import { useState } from "react";

import { BaseCard } from "../../common/components/cards/BaseCard";
import { CommonDialog } from "../../common/components/dialogs";
import { RELATIVE_TIME_COLUMN_WIDTH } from "../../common/components/entity_table/tableColumns";
import { EntityReference } from "../../common/components/fields/CommonField";
import { RelativeTime } from "../../common/components/fields/RelativeTime";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../common/context";
import { useEntityProvider } from "../../common/context/EntityContext";
import { notifyError } from "../../common/hooks/useNotification";
import { CODE_FONT_FAMILY } from "../../common/theme";
import { ApiClientError } from "../../errors";
import { HeroPencilSquareIcon, HeroTrashIcon } from "../../icons";
import { IkEntity } from "../../types";
import {
  Button,
  DataTable,
  DataTableColumn,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  RenderCellParams,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
} from "../../ui";
import {
  GqlService,
  GqlServiceBuildSecret,
  REMOVE_SERVICE_BUILD_SECRET_MUTATION,
  SET_SERVICE_BUILD_SECRET_MUTATION,
} from "../graphql";

const BUILD_SECRET_NAME_RE = /^[A-Za-z_][A-Za-z0-9_]{0,127}$/;

const READ_ONLY_REASON = "Only service and project owners can edit";

const usageExample = (name: string) =>
  `RUN --mount=type=secret,id=${name},env=${name} \\\n    npm ci`;

const UsageExample = ({ name }: { name: string }) => (
  <pre className="m-0 mt-1 overflow-auto rounded-code bg-canvas px-4 py-3 font-mono text-(length:--text-body2) whitespace-pre">
    {usageExample(name)}
  </pre>
);

const FieldHeading = ({ id, children }: { id?: string; children: string }) => (
  <div id={id} className="mt-2 mb-1 text-body2 font-medium text-fg-muted">
    {children}
  </div>
);

interface ServiceSecretsProps {
  service: GqlService;
}

export const ServiceSecrets = ({ service }: ServiceSecretsProps) => {
  const { ikApi } = useConfig();
  const { actions, refreshEntity } = useEntityProvider();
  const canEdit = actions.includes("edit");
  const [editing, setEditing] = useState<GqlServiceBuildSecret | "new" | null>(
    null,
  );
  const [removing, setRemoving] = useState<GqlServiceBuildSecret | null>(null);
  const [busy, setBusy] = useState(false);
  const secrets = service.buildSecrets ?? [];

  const remove = async (name: string): Promise<void> => {
    setBusy(true);
    try {
      await ikApi.graphqlRequest(REMOVE_SERVICE_BUILD_SECRET_MUTATION, {
        serviceId: service.id,
        name,
      });
      setRemoving(null);
      refreshEntity?.();
    } catch (e) {
      notifyError(e);
    } finally {
      setBusy(false);
    }
  };

  const columns: DataTableColumn<GqlServiceBuildSecret>[] = [
    {
      field: "name",
      headerName: "Name",
      flex: 1,
      minWidth: 160,
      renderCell: (params: RenderCellParams<GqlServiceBuildSecret>) => (
        <span
          className="truncate"
          style={{ fontFamily: CODE_FONT_FAMILY }}
          title={params.row.name}
        >
          {params.row.name}
        </span>
      ),
    },
    {
      field: "scope",
      headerName: "Scope",
      width: 100,
      sortable: false,
      renderCell: () => "Build",
    },
    {
      field: "source",
      headerName: "Source",
      flex: 1.5,
      minWidth: 200,
      sortable: false,
      renderCell: (params: RenderCellParams<GqlServiceBuildSecret>) => {
        const { secret, secretKey } = params.row;
        if (params.row.source !== "secret" || !secret) {
          return <span className="text-fg-muted">Stored value</span>;
        }
        return (
          <div className="flex min-w-0 items-center gap-1">
            <div className="min-w-0 truncate">
              <EntityReference
                id={secret.id}
                entityName="secret"
                name={secret.name}
                provider={secret.secretProvider}
              />
            </div>
            <span
              className="shrink-0 text-fg-muted"
              style={{ fontFamily: CODE_FONT_FAMILY }}
            >
              → {secretKey}
            </span>
          </div>
        );
      },
    },
    {
      field: "updatedAt",
      headerName: "Updated",
      width: RELATIVE_TIME_COLUMN_WIDTH,
      renderCell: (params: RenderCellParams<GqlServiceBuildSecret>) =>
        params.row.updatedAt ? (
          <RelativeTime date={params.row.updatedAt} compact />
        ) : null,
    },
    ...(canEdit
      ? [
          {
            field: "actions",
            headerName: "",
            width: 90,
            sortable: false,
            align: "right" as const,
            renderCell: (params: RenderCellParams<GqlServiceBuildSecret>) => (
              <div className="flex items-center justify-end">
                <IconButton
                  title="Edit secret"
                  aria-label={`Edit ${params.row.name}`}
                  size="small"
                  onClick={() => setEditing(params.row)}
                >
                  <HeroPencilSquareIcon fontSize="small" />
                </IconButton>
                <IconButton
                  title="Remove secret"
                  aria-label={`Remove ${params.row.name}`}
                  size="small"
                  onClick={() => setRemoving(params.row)}
                >
                  <HeroTrashIcon fontSize="small" />
                </IconButton>
              </div>
            ),
          },
        ]
      : []),
  ];

  return (
    <BaseCard
      name="Secrets"
      actions={
        <Tooltip title={canEdit ? null : READ_ONLY_REASON}>
          <span className="inline-flex">
            <Button
              variant="outlined"
              disabled={!canEdit}
              onClick={() => setEditing("new")}
            >
              Add secret
            </Button>
          </span>
        </Tooltip>
      }
    >
      <div className="col-span-full min-w-0">
        <DataTable
          rows={secrets}
          getRowId={(row) => row.id}
          columns={columns}
          hideFooter
          mobileCards
          emptyLabel="No secrets yet"
        />
      </div>
      {removing && (
        <CommonDialog
          open
          onClose={() => setRemoving(null)}
          title={`Remove ${removing.name}?`}
          content={
            <p className="m-0 text-body2">
              {removing.source === "inline"
                ? "The stored value is deleted and can't be recovered. "
                : ""}
              Builds whose Dockerfile mounts {removing.name} will fail until it
              is added again.
            </p>
          }
          actions={
            <Button
              color="error"
              variant="contained"
              loading={busy}
              onClick={() => void remove(removing.name)}
            >
              Remove
            </Button>
          }
        />
      )}
      {editing && (
        <BuildSecretDialog
          service={service}
          existing={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            refreshEntity?.();
          }}
        />
      )}
    </BaseCard>
  );
};

interface BuildSecretDialogProps {
  service: GqlService;
  existing: GqlServiceBuildSecret | null;
  onClose: () => void;
  onSaved: () => void;
}

const BuildSecretDialog = ({
  service,
  existing,
  onClose,
  onSaved,
}: BuildSecretDialogProps) => {
  const { ikApi } = useConfig();
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );
  const [name, setName] = useState(existing?.name ?? "");
  const [source, setSource] = useState<"inline" | "secret">(
    existing?.source ?? "inline",
  );
  const [value, setValue] = useState("");
  const [secretId, setSecretId] = useState<string | null>(
    existing?.secret?.id ?? null,
  );
  const [secretKey, setSecretKey] = useState(existing?.secretKey ?? "");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const trimmedName = name.trim();
  const nameInvalid = !BUILD_SECRET_NAME_RE.test(trimmedName);
  const duplicate =
    !existing &&
    (service.buildSecrets ?? []).some((secret) => secret.name === trimmedName);
  const incomplete =
    source === "inline" ? value === "" : !secretId || secretKey.trim() === "";

  const save = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      await ikApi.graphqlRequest(SET_SERVICE_BUILD_SECRET_MUTATION, {
        serviceId: service.id,
        name: trimmedName,
        ...(source === "inline"
          ? { value }
          : { secretId, secretKey: secretKey.trim() }),
      });
      onSaved();
    } catch (e) {
      if (e instanceof ApiClientError && e.status < 500) {
        setSaveError(e.message);
      } else {
        notifyError(e);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>
        {existing ? `Edit ${existing.name}` : "Add build secret"}
      </DialogTitle>
      <DialogContent>
        {!existing && (
          <TextField
            label="Name"
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              setSaveError(null);
            }}
            required
            error={trimmedName !== "" && (nameInvalid || duplicate)}
            helperText={
              duplicate
                ? "The service already has a build secret with this name"
                : nameInvalid && trimmedName !== ""
                  ? "Letters, digits and '_', not starting with a digit"
                  : "The secret id in the Dockerfile, e.g. GITHUB_TOKEN"
            }
            inputProps={{ style: { fontFamily: CODE_FONT_FAMILY } }}
            fullWidth
            margin="normal"
            autoFocus
          />
        )}
        <FieldHeading id="build-secret-source">Source</FieldHeading>
        <ToggleButtonGroup
          value={source}
          exclusive
          size="small"
          fullWidth
          aria-labelledby="build-secret-source"
          onChange={(_, next: "inline" | "secret" | null) => {
            if (next) setSource(next);
            setSaveError(null);
          }}
        >
          <ToggleButton value="inline">Value</ToggleButton>
          <ToggleButton value="secret">From a secret</ToggleButton>
        </ToggleButtonGroup>
        <div className="mt-6">
          {source === "inline" ? (
            <TextField
              label="Value"
              type="password"
              autoComplete="off"
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                setSaveError(null);
              }}
              required
              helperText={
                existing?.source === "inline"
                  ? "The stored value is not shown; enter a new one to replace it"
                  : "Stored encrypted"
              }
              fullWidth
              margin="dense"
            />
          ) : (
            <>
              <ReferenceInput
                ikApi={ikApi}
                buffer={buffer}
                setBuffer={setBuffer}
                entity_name="secrets"
                showFields={["name"]}
                access="write"
                value={secretId}
                onChange={(id: string | null) => {
                  setSecretId(id);
                  setSaveError(null);
                }}
                label="Secret"
                placeholder="Select secret…"
                required
              />
              <TextField
                label="Key"
                value={secretKey}
                onChange={(e) => {
                  setSecretKey(e.target.value);
                  setSaveError(null);
                }}
                required
                helperText="The key inside the secret whose value the build gets"
                fullWidth
                margin="normal"
              />
            </>
          )}
        </div>
        {saveError && (
          <p role="alert" className="m-0 mt-2 text-body2 text-error">
            {saveError}
          </p>
        )}
        <p className="m-0 mt-4 text-body2 text-fg-muted">
          Read it in the Dockerfile with a secret mount:
        </p>
        <UsageExample name={nameInvalid ? "GITHUB_TOKEN" : trimmedName} />
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="contained"
          loading={saving}
          disabled={nameInvalid || duplicate || incomplete}
          onClick={() => void save()}
        >
          {existing ? "Save" : "Add"}
        </Button>
      </DialogActions>
    </Dialog>
  );
};
