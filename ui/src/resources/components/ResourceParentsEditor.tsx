import { useEffect, useMemo, useRef, useState } from "react";

import ArrayReferenceInput from "../../common/components/inputs/ArrayReferenceInput";
import { useConfig } from "../../common/context";
import { notifyError } from "../../common/hooks/useNotification";
import { IkEntity } from "../../types";
import { ENTITY_STATE } from "../../utils/constants";
import { GqlResource } from "../graphql";

const TEMPLATE_PARENTS_QUERY = `
  query ResourceTemplateParents($id: UUID!) {
    template(id: $id) {
      id
      parents {
        id
        name
      }
    }
  }
`;

const PARENT_TEMPLATES_QUERY = `
  query ResourceParentTemplates($filter: JSON) {
    resources(filter: $filter) {
      id
      template {
        id
        name
      }
    }
  }
`;

interface TemplateRef {
  id: string;
  name: string;
}

export interface ResourceParentsEditorProps {
  resource: GqlResource;
  value: string[];
  onChange: (parentIds: string[]) => void;
  onStaleSelectionChange?: (hasStaleSelection: boolean) => void;
}

export const ResourceParentsEditor = ({
  resource,
  value,
  onChange,
  onStaleSelectionChange,
}: ResourceParentsEditorProps) => {
  const { ikApi } = useConfig();
  const [templateParents, setTemplateParents] = useState<TemplateRef[] | null>(
    null,
  );
  const [buffer, setBuffer] = useState<Record<string, IkEntity[]>>({});
  const [templateOf, setTemplateOf] = useState<Record<string, TemplateRef>>(
    () =>
      Object.fromEntries(
        (resource.parents ?? []).map((parent) => [
          String(parent.id),
          {
            id: String(parent.template?.id),
            name: parent.template?.name ?? "Unknown template",
          },
        ]),
      ),
  );
  const [linkedIds] = useState<string[]>(() => [
    ...new Set([
      ...(resource.parents ?? []).map((parent) => String(parent.id)),
      ...value,
    ]),
  ]);

  const requestedIdsRef = useRef(new Set<string>());

  const templateId = resource.template?.id;

  useEffect(() => {
    if (!templateId) return;
    let cancelled = false;
    ikApi
      .graphqlRequest<{ template: { parents: TemplateRef[] | null } | null }>(
        TEMPLATE_PARENTS_QUERY,
        { id: templateId },
      )
      .then((response) => {
        if (!cancelled) setTemplateParents(response.template?.parents ?? []);
      })
      .catch(notifyError);
    return () => {
      cancelled = true;
    };
  }, [ikApi, templateId]);

  useEffect(() => {
    const unknownIds = linkedIds.filter(
      (id) => !templateOf[id] && !requestedIdsRef.current.has(id),
    );
    if (unknownIds.length === 0) return;
    unknownIds.forEach((id) => requestedIdsRef.current.add(id));
    let cancelled = false;
    ikApi
      .graphqlRequest<{
        resources: { id: string; template: TemplateRef | null }[];
      }>(PARENT_TEMPLATES_QUERY, { filter: { id: unknownIds } })
      .then((response) => {
        if (cancelled) return;
        setTemplateOf((prev) => ({
          ...prev,
          ...Object.fromEntries(
            response.resources
              .filter((parent) => parent.template)
              .map((parent) => [
                String(parent.id),
                {
                  id: String(parent.template!.id),
                  name: parent.template!.name,
                },
              ]),
          ),
        }));
      })
      .catch(notifyError);
    return () => {
      cancelled = true;
    };
  }, [ikApi, linkedIds, templateOf]);

  const groups = useMemo(() => {
    if (templateParents === null) return [];
    const allowedIds = new Set(templateParents.map((tp) => String(tp.id)));
    const staleGroups = new Map<
      string,
      { id: string; name: string; parentIds: string[] }
    >();
    for (const parentId of linkedIds) {
      const template = templateOf[parentId];
      if (!template || allowedIds.has(template.id)) continue;
      const group = staleGroups.get(template.id) ?? {
        ...template,
        parentIds: [],
      };
      group.parentIds.push(parentId);
      staleGroups.set(template.id, group);
    }
    return [
      ...templateParents.map((tp) => ({
        id: String(tp.id),
        name: tp.name,
        stale: false,
        filter: { template_id: [tp.id] },
      })),
      ...[...staleGroups.values()].map((group) => ({
        id: group.id,
        name: group.name,
        stale: true,
        filter: { id: group.parentIds },
      })),
    ];
  }, [templateParents, linkedIds, templateOf]);

  const hasStaleSelection = groups.some(
    (group) =>
      group.stale && value.some((id) => templateOf[id]?.id === group.id),
  );

  useEffect(() => {
    onStaleSelectionChange?.(hasStaleSelection);
  }, [hasStaleSelection, onStaleSelectionChange]);

  if (templateParents === null) return null;

  if (groups.length === 0) {
    return (
      <span className="text-sm opacity-70">
        This resource's template defines no parent templates.
      </span>
    );
  }

  const idsInGroup = (groupId: string) =>
    value.filter((id) => templateOf[id]?.id === groupId);

  return (
    <div className="flex flex-col gap-2">
      {groups.map((group) =>
        group.stale && idsInGroup(group.id).length === 0 ? (
          <p key={group.id} className="m-0 text-body2 text-fg-muted">
            {`Parent (${group.name}) will be removed on save: ${resource.template?.name ?? "this resource's template"} no longer has ${group.name} as a parent template.`}
          </p>
        ) : (
          <ArrayReferenceInput
            key={group.id}
            ikApi={ikApi}
            buffer={buffer}
            setBuffer={setBuffer}
            bufferKey={group.id}
            entity_name="resources"
            fields={["name", "state", "template.id", "template.name", "id"]}
            showFields={["template.name", "name"]}
            filter={group.filter}
            optionFilter={(option: IkEntity) =>
              String(option.id) !== String(resource.id) &&
              (group.stale
                ? value.includes(String(option.id))
                : String(option.state ?? "").toLowerCase() ===
                  ENTITY_STATE.PROVISIONED)
            }
            label={`Parent (${group.name})`}
            error={group.stale && idsInGroup(group.id).length > 0}
            helpertext={
              group.stale
                ? `${group.name} is no longer a parent template of this resource's template; remove these parents to save.`
                : undefined
            }
            multiple={group.stale}
            value={
              group.stale
                ? idsInGroup(group.id)
                : (idsInGroup(group.id)[0] ?? null)
            }
            onChange={(selectedIds: string[]) => {
              const ids = selectedIds.map(String);
              setTemplateOf((prev) => ({
                ...prev,
                ...Object.fromEntries(
                  ids.map((id) => [id, { id: group.id, name: group.name }]),
                ),
              }));
              onChange([
                ...value.filter((id) => templateOf[id]?.id !== group.id),
                ...ids,
              ]);
            }}
          />
        ),
      )}
    </div>
  );
};
