import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";
import { entityIcons } from "../common/components/entities/entityIcons";

/** Create shortcuts for a code repository: a template version or executor. */
export const sourceCodeCreateOptions = (sourceCode: {
  id?: string;
  defaultBranch?: string | null;
}): CreateMenuOption[] =>
  sourceCode.id
    ? [
        {
          label: "Template Version",
          buttonLabel: "Create Version",
          icon: entityIcons.source_code_version,
          path: "source_code_versions/create",
          state: {
            source_code_id: sourceCode.id,
            source_code_branch: sourceCode.defaultBranch ?? undefined,
          },
          permission: "api:source_code_version",
        },
        {
          label: "Executor",
          icon: entityIcons.executor,
          path: "executors/create",
          state: { source_code_id: sourceCode.id },
          permission: "api:executor",
        },
      ]
    : [];
