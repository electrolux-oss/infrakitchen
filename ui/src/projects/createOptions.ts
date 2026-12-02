import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";

/** Create shortcuts for a project: a resource in it. */
export const projectCreateOptions = (project: {
  id?: string;
}): CreateMenuOption[] =>
  project.id
    ? [
        {
          label: "Resource",
          path: "resources/create",
          state: { project_id: project.id },
          permission: "api:resource",
        },
      ]
    : [];
