import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";
import { ENTITY_STATUS } from "../utils/constants";

/**
 * Create shortcuts for a template version: a resource from it. The resource
 * form only offers versions that finished processing.
 */
export const sourceCodeVersionCreateOptions = (version: {
  id?: string;
  status?: string | null;
  template?: { id?: string } | null;
}): CreateMenuOption[] =>
  version.id &&
  version.template?.id &&
  version.status?.toLowerCase() === ENTITY_STATUS.DONE
    ? [
        {
          label: "Resource",
          path: "resources/create",
          state: {
            template_id: version.template.id,
            source_code_version_id: version.id,
          },
          permission: "api:resource",
        },
      ]
    : [];
