import type { CreatePrefillState } from "../common";
import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";
import { entityIcons } from "../common/components/entities/entityIcons";
import { ENTITY_STATE } from "../utils/constants";

/**
 * Create shortcuts for a resource or executor that keeps its state in this
 * storage. The storage's integration is preselected too, because the storage
 * pickers only list cloud storages whose integration is selected. Empty until
 * the storage is provisioned, since the pickers can't select it before then.
 */
export const storageCreateOptions = (storage: {
  id?: string;
  state?: string | null;
  integration?: { id?: string } | null;
}): CreateMenuOption[] => {
  const provisioned =
    String(storage.state ?? "").toLowerCase() === ENTITY_STATE.PROVISIONED;
  if (!storage.id || !provisioned) return [];
  const state: CreatePrefillState = {
    storage_id: storage.id,
    integration_ids: storage.integration?.id ? [storage.integration.id] : [],
  };
  return [
    {
      label: "Resource",
      icon: entityIcons.resource,
      path: "resources/create",
      state,
      permission: "api:resource",
    },
    {
      label: "Executor",
      icon: entityIcons.executor,
      path: "executors/create",
      state,
      permission: "api:executor",
    },
  ];
};
