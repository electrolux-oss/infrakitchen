import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";
import { ENTITY_STATUS } from "../utils/constants";

/**
 * Create shortcuts for a template: a resource from it, unless the template is
 * disabled. Status arrives in its display casing (e.g. "DISABLED").
 */
export const templateCreateOptions = (template: {
  id?: string;
  status?: string | null;
  canCreateResource?: boolean | null;
}): CreateMenuOption[] =>
  template.id &&
  String(template.status ?? "").toLowerCase() !== ENTITY_STATUS.DISABLED &&
  template.canCreateResource !== false
    ? [
        {
          label: "Resource",
          path: "resources/create",
          state: { template_id: template.id },
          permission: "api:resource",
          permissionAction: "read",
        },
      ]
    : [];
