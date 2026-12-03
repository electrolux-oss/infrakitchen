import { HeroPlusCircleIcon, HeroXMarkIcon } from "../../icons";
import { Dialog, DialogContent, DialogTitle, IconButton } from "../../ui";
import {
  integrationTypeLabels,
  integrationTypes,
  pickableProviders,
} from "../constants";
import type { Provider } from "../types";

function ProviderRow({
  provider,
  onSelect,
}: {
  provider: Provider;
  onSelect: (provider: Provider) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onSelect(provider)}
      className="group flex w-full cursor-pointer items-center gap-3 rounded-surface border-0 bg-transparent p-2 text-left text-fg transition-colors duration-100 hover:bg-hover focus-visible:bg-hover focus-visible:outline-2 focus-visible:outline-primary/35"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-surface border border-solid border-divider bg-canvas">
        <provider.icon width="24" height="24" />
      </span>
      <span className="min-w-0 flex-1 truncate text-body2 font-medium">
        {provider.name}
      </span>
      <HeroPlusCircleIcon className="size-5! shrink-0 text-fg-muted group-hover:text-primary" />
    </button>
  );
}

/** Provider catalog grouped by integration type; picking one opens its setup. */
export function IntegrationCreateDialog({
  onSelect,
  onClose,
}: {
  onSelect: (provider: Provider) => void;
  onClose: () => void;
}) {
  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth>
      <div className="flex items-center justify-between px-6 pt-5 pb-3">
        <DialogTitle className="p-0 text-(length:--text-body1) leading-[1.4] font-semibold">
          Create integration
        </DialogTitle>
        <IconButton
          className="shrink-0 text-fg-muted hover:bg-hover"
          onClick={onClose}
          size="small"
          aria-label="Close Dialog"
        >
          <HeroXMarkIcon fontSize="small" />
        </IconButton>
      </div>
      <DialogContent dividers>
        <div className="flex flex-col gap-6">
          {integrationTypes.map((type) => {
            const items = pickableProviders.filter((p) => p.type === type);
            if (items.length === 0) return null;
            return (
              <section key={type}>
                <h3 className="m-0 mb-2 text-caption font-semibold tracking-wide text-fg-muted uppercase">
                  {integrationTypeLabels[type]}
                </h3>
                <div className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2 lg:grid-cols-3">
                  {items.map((provider) => (
                    <ProviderRow
                      key={provider.slug}
                      provider={provider}
                      onSelect={onSelect}
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      </DialogContent>
    </Dialog>
  );
}
