import { Suspense, useEffect, useMemo, useRef, useState } from "react";

import { NavigationType, useLocation, useNavigationType } from "react-router";

import {
  CreateDialogContextValue,
  CreateDialogProvider,
  useRegisteredCreatePrefills,
} from "../../../common/context/CreateDialogContext";
import { useLocalStorage } from "../../../common/context/UIStateContext";
import { GradientCircularProgress } from "../../../common/GradientCircularProgress";
import { HeroXMarkIcon } from "../../../icons";
import {
  integrationTypeLabels,
  pickableProviders,
} from "../../../integrations/constants";
import {
  Dialog,
  DialogContent,
  DialogContentText,
  DialogTitle,
  IconButton,
  ListItemIcon,
  ListItemText,
  MenuItem,
  Select,
} from "../../../ui";

import type { AllowedCreateEntityType } from "./createEntityTypes";

const LAST_TYPE_STORAGE_KEY = "global_create_last_type";

function TypeOption({ type }: { type: AllowedCreateEntityType }) {
  return (
    <span className="flex items-center gap-2">
      <span className="inline-flex text-primary [&_svg]:size-4">
        {type.icon}
      </span>
      {type.label}
    </span>
  );
}

/**
 * Create dialog: pick the entity type at the top and its create
 * form shows below, prefilled from the page the user is on. Render it only
 * while open, so each opening starts fresh.
 */
export function GlobalCreateDialog({
  types,
  initialTypeKey,
  onClose,
}: {
  /** Entity types the user may create, in menu order. */
  types: AllowedCreateEntityType[];
  /** Type to preselect, overriding the page/last-used default. */
  initialTypeKey?: string;
  onClose: () => void;
}) {
  const prefills = useRegisteredCreatePrefills();
  const { get: getStored, setKey: setStored } =
    useLocalStorage<Record<string, string>>();
  // Mounted per opening: start from the type the current page offers prefill
  // for, else the type created last.
  const [typeKey, setTypeKey] = useState(() => {
    const initial = types.find((type) => type.key === initialTypeKey);
    if (initial) return initial.key;
    const fromPage = types.find((type) => prefills[type.path]);
    const last = types.find(
      (type) => type.key === getStored(LAST_TYPE_STORAGE_KEY),
    );
    return (fromPage ?? last ?? types[0])?.key ?? "";
  });
  const [provider, setProvider] = useState("");

  const type = types.find((t) => t.key === typeKey);

  const handleTypeChange = (key: string) => {
    setTypeKey(key);
    setProvider("");
  };

  // Close when the user leaves the page. A push is the form saving and opening
  // what it created, so its type is remembered; back/forward just closes. The
  // page underneath may rewrite its own URL in place (default tab, saved
  // filters): that is a replace and must not throw the form away.
  const location = useLocation();
  const navigationType = useNavigationType();
  const openedAtRef = useRef(location.key);
  useEffect(() => {
    if (location.key === openedAtRef.current) return;
    if (navigationType === NavigationType.Replace) return;
    if (navigationType === NavigationType.Push && typeKey) {
      setStored(LAST_TYPE_STORAGE_KEY, typeKey);
    }
    onClose();
  }, [location.key, navigationType, typeKey, setStored, onClose]);

  const pagePrefill = type ? prefills[type.path] : undefined;
  const contextValue = useMemo<CreateDialogContextValue>(
    () => ({
      state: pagePrefill ?? {},
      params: provider ? { provider } : {},
      close: onClose,
    }),
    [pagePrefill, provider, onClose],
  );

  const showForm = type && (!type.needsProvider || provider);
  const FormComponent = type?.Component;

  const regularTypes = types.filter((t) => !t.admin);
  const adminTypes = types.filter((t) => t.admin);

  const header = (
    <div className="flex items-center justify-between gap-3 px-6 pt-5 pb-3 text-(length:--text-body1) leading-[1.4] font-semibold">
      {/* Pickers wrap on narrow screens; the close button stays top right. */}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
        {/* Only the label is the heading, so it alone names the dialog. */}
        <DialogTitle className="p-0 text-(length:--text-body1) leading-[1.4] font-semibold">
          Create
        </DialogTitle>
        <Select
          value={typeKey}
          onChange={(event) => handleTypeChange(event.target.value as string)}
          aria-label="Entity type"
          className="w-64 max-w-full"
          renderValue={() => (type ? <TypeOption type={type} /> : null)}
        >
          {regularTypes.map((t) => (
            <MenuItem key={t.key} value={t.key}>
              <TypeOption type={t} />
            </MenuItem>
          ))}
          {adminTypes.length > 0 && (
            <li
              role="presentation"
              className="mx-1 mt-1 border-t border-divider px-4 pt-2 pb-1 text-caption text-fg-muted uppercase"
            >
              Administration
            </li>
          )}
          {adminTypes.map((t) => (
            <MenuItem key={t.key} value={t.key}>
              <TypeOption type={t} />
            </MenuItem>
          ))}
        </Select>
        {type?.needsProvider && (
          <Select
            value={provider}
            onChange={(event) => setProvider(event.target.value as string)}
            aria-label="Integration provider"
            className="w-64 max-w-full"
            displayEmpty
            renderValue={(value) => {
              const selected = pickableProviders.find((p) => p.slug === value);
              return selected ? (
                selected.name
              ) : (
                <span className="text-fg-muted">Select provider</span>
              );
            }}
          >
            {pickableProviders.map((p) => (
              <MenuItem key={p.slug} value={p.slug}>
                <ListItemIcon>
                  <p.icon />
                </ListItemIcon>
                <ListItemText>{p.name}</ListItemText>
                <span className="ml-4 text-caption text-fg-muted">
                  {integrationTypeLabels[p.type]}
                </span>
              </MenuItem>
            ))}
          </Select>
        )}
      </div>
      <IconButton
        className="ml-2 shrink-0 text-fg-muted hover:bg-hover"
        onClick={onClose}
        size="small"
        aria-label="Close Dialog"
      >
        <HeroXMarkIcon fontSize="small" />
      </IconButton>
    </div>
  );

  // The create page brings its own scrolling body and Save/Cancel footer.
  const content =
    showForm && FormComponent ? (
      <Suspense
        fallback={
          <DialogContent dividers className="flex justify-center">
            <GradientCircularProgress />
          </DialogContent>
        }
      >
        <CreateDialogProvider value={contextValue}>
          {/* A new key per type/provider mounts a fresh form. */}
          <FormComponent key={`${type.key}:${provider}`} />
        </CreateDialogProvider>
      </Suspense>
    ) : (
      <DialogContent dividers>
        <DialogContentText>
          {type?.needsProvider
            ? "Select the provider to set up an integration for."
            : "Select what to create."}
        </DialogContentText>
      </DialogContent>
    );

  return (
    <Dialog
      open
      onClose={(_, reason) => {
        // A stray click outside must not throw away a half-filled form.
        if (reason !== "backdropClick") onClose();
      }}
      maxWidth="md"
      fullWidth
      className="h-[calc(100%-64px)]"
    >
      {header}
      {content}
    </Dialog>
  );
}
