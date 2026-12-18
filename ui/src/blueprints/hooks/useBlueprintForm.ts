import {
  SetStateAction,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useConfig } from "../../common";
import { SelectedResource } from "../../common/components/dialogs/CascadeActionDialog";
import { WiringRule } from "../../common/components/viewers/Wiring/types";
import { TemplatePorts } from "../../common/components/viewers/Wiring/WiringCanvas.types";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { TEMPLATE_PORTS_QUERY } from "../../source_code_versions/graphql";
import { GqlTemplate, GqlTemplateShort } from "../../templates/graphql";
import { IkEntity } from "../../types";
import { randomUUID } from "../../utils/uuid";
import { NodeTemplate, newNodeId, withNodeNames } from "../nodes";
import { ConstantBlock, ConstantType, ExternalTemplate } from "../types";

export interface MissingParentInfo {
  parentId: string;
  parentName: string;
  abstract: boolean;
}

interface SourceConfigItem {
  name: string;
  required?: boolean;
  default?: unknown;
}

interface SourceConfigTemplateReferenceItem {
  referenceTemplateId: string;
  templateId: string;
  inputConfigName: string;
  outputConfigName: string;
}

interface BatchTemplatePortsItem {
  template: GqlTemplate;
  configs: SourceConfigItem[];
  outputs: Array<{ name: string }>;
  references: SourceConfigTemplateReferenceItem[];
  requiredConfigs: string[];
  ancestors?: Array<{ id: string; name: string; childId: string }>;
}

interface BatchTemplatePortsResponse {
  templatePorts: BatchTemplatePortsItem[];
}

interface UseBlueprintFormOptions {
  setValue: (name: string, value: any) => void;
  watch: (name: string) => any;
}

export function useBlueprintForm({ setValue, watch }: UseBlueprintFormOptions) {
  const { ikApi } = useConfig();
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );
  // One entry per copy of a template, `id` being the node id
  const [nodeTemplates, setNodeTemplates] = useState<
    NodeTemplate<GqlTemplateShort>[]
  >([]);
  const selectedTemplates = nodeTemplates;
  // Names follow the order of the copies, so they stay as the run page and
  // the server show them when copies are added, removed or sorted
  const setSelectedTemplates = useCallback(
    (next: SetStateAction<NodeTemplate<GqlTemplateShort>[]>) =>
      setNodeTemplates((prev) =>
        withNodeNames(typeof next === "function" ? next(prev) : next),
      ),
    [],
  );
  const [templatePorts, setTemplatePorts] = useState<
    Record<string, TemplatePorts>
  >({});

  // Parent info per template (fetched from full template details)
  const [templateParents, setTemplateParents] = useState<
    Record<string, GqlTemplateShort[]>
  >({});

  // External (input) templates pinned as parents on the canvas
  const [externalTemplates, setExternalTemplates] = useState<
    ExternalTemplate[]
  >([]);

  // Constant blocks pinned on the canvas
  const [constants, setConstants] = useState<ConstantBlock[]>([]);

  // Read current wiring from form - note: intentionally not memoised so that
  // it is always fresh when passed out via the return value.  Callbacks that
  // need the value read it via `watch("wiring")` internally to avoid stale
  // closures.
  const currentWiring: WiringRule[] = watch("wiring") || [];

  const buildExtraSourceIds = useCallback(
    (templates: ExternalTemplate[]) => new Set(templates.map((t) => t.id)),
    [],
  );

  // Store ports and parents from a TEMPLATE_PORTS_QUERY response
  const applyPortsResponse = useCallback((resp: BatchTemplatePortsResponse) => {
    const newPorts: Record<string, TemplatePorts> = {};
    const newParents: Record<string, GqlTemplateShort[]> = {};
    for (const item of resp.templatePorts) {
      newPorts[item.template.id] = {
        inputs: item.configs.map((c) => c.name),
        inputMeta: Object.fromEntries(
          item.configs.map((c) => [
            c.name,
            { required: Boolean(c.required), default: c.default },
          ]),
        ),
        outputs: item.outputs.map((o) => o.name),
        configs: item.requiredConfigs ?? [],
        references: item.references.map((r) => ({
          input: r.inputConfigName,
          sourceTemplateId: r.referenceTemplateId,
          output: r.outputConfigName,
        })),
        ancestors: item.ancestors ?? [],
      };
      newParents[item.template.id] = item.template.parents || [];
    }
    setTemplatePorts((prev) => ({ ...prev, ...newPorts }));
    setTemplateParents((prev) => ({ ...prev, ...newParents }));
  }, []);

  // ── Batch fetch ports, parents, and references for multiple templates ──
  const fetchBatchPorts = useCallback(
    async (
      templateIds: string[],
      opts?: {
        /** Extra template IDs that are valid wiring sources (external templates) */
        extraSourceIds?: Set<string>;
        /** If true, skip auto-wiring (edit page restores wiring from saved data) */
        skipAutoWire?: boolean;
        /** Nodes the wires connect; required for auto-wiring */
        nodes?: NodeTemplate<GqlTemplateShort>[];
        /** Nodes above each node, to pick which copy of a source to wire */
        nodeAncestors?: Record<string, Set<string>>;
      },
    ) => {
      if (templateIds.length === 0) return;

      // Include external template IDs in the batch so we also fetch their ports
      const allIds = [
        ...new Set([...templateIds, ...(opts?.extraSourceIds || [])]),
      ];

      try {
        const resp = (await ikApi.graphqlRequest(TEMPLATE_PORTS_QUERY, {
          templateIds: allIds,
        })) as BatchTemplatePortsResponse;

        applyPortsResponse(resp);

        // Auto-wire from references (unless skipAutoWire). A reference to a
        // template with several copies is wired from the copy above the
        // target, else left for the user to wire.
        if (!opts?.skipAutoWire && opts?.nodes) {
          const nodes = opts.nodes;
          const sourceNodeOf = (templateId: string, targetId: string) => {
            const copies = nodes.filter((n) => n.templateId === templateId);
            if (copies.length === 1) return copies[0].id;
            if (copies.length === 0 && opts.extraSourceIds?.has(templateId)) {
              return templateId;
            }
            const above = copies.filter((n) =>
              opts.nodeAncestors?.[targetId]?.has(n.id),
            );
            return above.length === 1 ? above[0].id : null;
          };

          const unique: WiringRule[] = [];
          const uniqueKeys = new Set<string>();
          for (const item of resp.templatePorts) {
            for (const ref of item.references) {
              for (const target of nodes) {
                if (target.templateId !== ref.templateId) continue;
                const source = sourceNodeOf(ref.referenceTemplateId, target.id);
                if (!source) continue;

                const key = `${source}|${ref.outputConfigName}|${target.id}|${ref.inputConfigName}`;
                if (uniqueKeys.has(key)) {
                  continue;
                }
                uniqueKeys.add(key);

                unique.push({
                  source_template_id: source,
                  source_output: ref.outputConfigName,
                  target_template_id: target.id,
                  target_variable: ref.inputConfigName,
                });
              }
            }
          }

          if (unique.length > 0) {
            const existing: WiringRule[] = watch("wiring") || [];
            const merged = [...existing];
            const existingKeys = new Set(
              existing.map(
                (w) =>
                  `${w.source_template_id}|${w.source_output}|${w.target_template_id}|${w.target_variable}`,
              ),
            );
            for (const w of unique) {
              const key = `${w.source_template_id}|${w.source_output}|${w.target_template_id}|${w.target_variable}`;
              if (existingKeys.has(key)) {
                continue;
              }
              existingKeys.add(key);
              merged.push(w);
            }
            setValue("wiring", merged);
          }
        }
      } catch {
        // Fallback: set empty ports for all requested IDs
        const emptyPorts: Record<string, TemplatePorts> = {};
        for (const tid of allIds) {
          emptyPorts[tid] = { inputs: [], outputs: [], configs: [] };
        }
        setTemplatePorts((prev) => ({ ...prev, ...emptyPorts }));
      }
    },
    [ikApi, setValue, watch, applyPortsResponse],
  );

  const refreshAutoWiring = useCallback(
    (
      templates: NodeTemplate<GqlTemplateShort>[],
      externals: ExternalTemplate[],
      clearWhenNotApplicable = false,
      nodeAncestors?: Record<string, Set<string>>,
    ) => {
      const canFetch =
        templates.length >= 2 ||
        (templates.length === 1 && externals.length > 0);

      if (canFetch) {
        fetchBatchPorts([...new Set(templates.map((t) => t.templateId))], {
          extraSourceIds: buildExtraSourceIds(externals),
          nodes: templates,
          nodeAncestors,
        });
        return;
      }

      if (clearWhenNotApplicable) {
        setValue("wiring", []);
      }
    },
    [buildExtraSourceIds, fetchBatchPorts, setValue],
  );

  // Sync ports & parents when selectedTemplates changes
  useEffect(() => {
    const missing = selectedTemplates.filter(
      (t) => !templatePorts[t.templateId] || !templateParents[t.templateId],
    );
    if (missing.length > 0) {
      fetchBatchPorts([...new Set(missing.map((t) => t.templateId))], {
        skipAutoWire: true,
      });
    }
  }, [selectedTemplates, templatePorts, templateParents, fetchBatchPorts]);

  const missingParents: Record<string, MissingParentInfo[]> = useMemo(() => {
    const selectedIds = new Set(selectedTemplates.map((t) => t.templateId));
    const result: Record<string, MissingParentInfo[]> = {};

    for (const t of selectedTemplates) {
      const parents = templateParents[t.templateId] || [];
      const missing = parents.filter((p) => !selectedIds.has(p.id));
      if (missing.length > 0) {
        result[t.id] = missing.map((p) => ({
          parentId: p.id,
          parentName: p.name,
          abstract: p.abstract,
        }));
      }
    }

    return result;
  }, [selectedTemplates, templateParents]);

  const missingParentTemplates: ExternalTemplate[] = useMemo(() => {
    const map = new Map<string, ExternalTemplate>();
    for (const infos of Object.values(missingParents)) {
      for (const info of infos) {
        if (!map.has(info.parentId)) {
          map.set(info.parentId, {
            id: info.parentId,
            name: info.parentName,
            abstract: info.abstract,
          });
        }
      }
    }
    return [...map.values()];
  }, [missingParents]);

  const handleExternalTemplateAdd = useCallback(
    (template: ExternalTemplate) => {
      if (externalTemplates.some((t) => t.id === template.id)) return;
      const newExternals = [...externalTemplates, template];
      setExternalTemplates(newExternals);

      refreshAutoWiring(selectedTemplates, newExternals);
    },
    [externalTemplates, selectedTemplates, refreshAutoWiring],
  );

  const handleExternalTemplateRemove = useCallback(
    (templateId: string) => {
      setExternalTemplates((prev) => prev.filter((t) => t.id !== templateId));

      // Remove wiring that references this external template
      const wiring: WiringRule[] = watch("wiring") || [];
      const newWiring = wiring.filter(
        (w) => w.source_template_id !== templateId,
      );
      setValue("wiring", newWiring);
    },
    [watch, setValue],
  );

  const handleConstantAdd = useCallback(
    (type: ConstantType, id: string = randomUUID()) => {
      const name = `constant_${constants.length + 1}`;
      setConstants((prev) => [...prev, { id, name, type }]);
    },
    [constants.length],
  );

  const handleConstantRemove = useCallback(
    (constantId: string) => {
      setConstants((prev) => prev.filter((c) => c.id !== constantId));

      // Remove wiring that references this constant
      const wiring: WiringRule[] = watch("wiring") || [];
      const newWiring = wiring.filter(
        (w) => w.source_template_id !== constantId,
      );
      setValue("wiring", newWiring);
    },
    [watch, setValue],
  );

  const handleConstantUpdate = useCallback(
    (constantId: string, name: string) => {
      setConstants((prev) =>
        prev.map((c) => (c.id === constantId ? { ...c, name } : c)),
      );

      // Wires from a constant carry its name, so they follow a rename
      const wiring: WiringRule[] = watch("wiring") || [];
      if (
        wiring.some(
          (w) =>
            w.source_template_id === constantId && w.source_output !== name,
        )
      ) {
        setValue(
          "wiring",
          wiring.map((w) =>
            w.source_template_id === constantId
              ? { ...w, source_output: name }
              : w,
          ),
        );
      }
    },
    [watch, setValue],
  );

  const handleConstantDefaultValueUpdate = useCallback(
    (constantId: string, defaultValue: string) => {
      setConstants((prev) =>
        prev.map((c) => (c.id === constantId ? { ...c, defaultValue } : c)),
      );
    },
    [],
  );

  // Sort by parent->child hierarchy (topological sort)
  const sortByHierarchy = useCallback(() => {
    const ids = selectedTemplates.map((t) => t.id);
    const idSet = new Set(ids);
    const templateMap = new Map(selectedTemplates.map((t) => [t.id, t]));

    // Build adjacency: parent -> children (within selected set)
    const childrenOf = new Map<string, Set<string>>();
    const inDegree = new Map<string, number>();
    for (const id of ids) {
      childrenOf.set(id, new Set());
      inDegree.set(id, 0);
    }

    for (const t of selectedTemplates) {
      const parents = new Set(
        (templateParents[t.templateId] || []).map((p) => p.id),
      );
      for (const p of selectedTemplates) {
        if (parents.has(p.templateId) && idSet.has(p.id)) {
          childrenOf.get(p.id)!.add(t.id);
          inDegree.set(t.id, (inDegree.get(t.id) || 0) + 1);
        }
      }
    }

    // Kahn's algorithm
    const queue = ids.filter((id) => (inDegree.get(id) || 0) === 0);
    const sorted: NodeTemplate<GqlTemplateShort>[] = [];

    while (queue.length > 0) {
      const id = queue.shift()!;
      sorted.push(templateMap.get(id)!);
      for (const child of childrenOf.get(id) || []) {
        const deg = (inDegree.get(child) || 1) - 1;
        inDegree.set(child, deg);
        if (deg === 0) queue.push(child);
      }
    }

    // Append any remaining (cycles) in original order
    const sortedIds = new Set(sorted.map((t) => t.id));
    for (const t of selectedTemplates) {
      if (!sortedIds.has(t.id)) sorted.push(t);
    }

    const isSameOrder =
      sorted.length === selectedTemplates.length &&
      sorted.every((t, index) => t.id === selectedTemplates[index].id);

    if (!isSameOrder) {
      setSelectedTemplates(sorted);
    }
  }, [selectedTemplates, templateParents, setSelectedTemplates]);

  // Auto-sort by hierarchy when parent info arrives
  useEffect(() => {
    if (selectedTemplates.length >= 2) {
      sortByHierarchy();
    }
    // Only re-run when templateParents changes (new parent info loaded)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [templateParents]);

  // Fill the form from a resource tree selection, one copy per resource.
  // Parents that are not in the list are pinned as external templates, then
  // wiring is generated from template references as when adding by hand.
  const prefillTemplates = useCallback(
    async (resources: SelectedResource[]) => {
      const templateIds = [...new Set(resources.map((r) => r.templateId))];
      if (templateIds.length === 0) return;
      let resp: BatchTemplatePortsResponse;
      try {
        resp = (await ikApi.graphqlRequest(TEMPLATE_PORTS_QUERY, {
          templateIds,
        })) as BatchTemplatePortsResponse;
      } catch (error) {
        notifyError(error);
        return;
      }
      applyPortsResponse(resp);

      const byId = new Map(
        resp.templatePorts.map((item) => [item.template.id, item.template]),
      );
      const selected: NodeTemplate<GqlTemplateShort>[] = [];
      const nodeOfResource = new Map<string, string>();
      for (const resource of resources) {
        const template = byId.get(resource.templateId);
        if (!template) continue;
        const id = newNodeId(
          template.id,
          selected.map((t) => t.id),
        );
        nodeOfResource.set(resource.id, id);
        selected.push({
          id,
          templateId: template.id,
          templateName: template.name,
          name: template.name,
          abstract: template.abstract,
          cloudResourceTypes: null,
          entityName: "template",
        });
      }
      const nodeAncestors: Record<string, Set<string>> = {};
      for (const resource of resources) {
        const id = nodeOfResource.get(resource.id);
        if (!id) continue;
        nodeAncestors[id] = new Set(
          resource.ancestorIds.flatMap((a) => nodeOfResource.get(a) ?? []),
        );
      }

      const selectedIds = new Set(selected.map((t) => t.templateId));
      const externals = new Map<string, ExternalTemplate>();
      for (const id of selectedIds) {
        for (const parent of byId.get(id)?.parents ?? []) {
          if (!selectedIds.has(parent.id) && !externals.has(parent.id)) {
            externals.set(parent.id, {
              id: parent.id,
              name: parent.name,
              abstract: parent.abstract,
            });
          }
        }
      }

      setSelectedTemplates(selected);
      setExternalTemplates([...externals.values()]);
      refreshAutoWiring(
        selected,
        [...externals.values()],
        false,
        nodeAncestors,
      );
    },
    [ikApi, applyPortsResponse, setSelectedTemplates, refreshAutoWiring],
  );

  // Add a single template (from canvas sidebar / drop)
  const handleTemplateAdd = useCallback(
    (template: GqlTemplateShort & { namingConvention?: string | null }) => {
      // Without a naming convention the resource name must be typed on each run
      if (
        template.namingConvention !== undefined &&
        !template.namingConvention
      ) {
        notify(
          `Template "${template.name}" has no naming convention. Set one on the template, or enter a resource name when running this blueprint.`,
          "warning",
        );
      }

      const node: NodeTemplate<GqlTemplateShort> = {
        ...template,
        id: newNodeId(
          template.id,
          selectedTemplates.map((t) => t.id),
        ),
        templateId: template.id,
        templateName: template.name,
        label: null,
      };
      const newSelected = [...selectedTemplates, node];
      setSelectedTemplates(newSelected);

      refreshAutoWiring(newSelected, externalTemplates);
      return node.id;
    },
    [
      selectedTemplates,
      setSelectedTemplates,
      externalTemplates,
      refreshAutoWiring,
    ],
  );

  const handleTemplateRemove = useCallback(
    (nodeId: string) => {
      const wiring: WiringRule[] = watch("wiring") || [];
      const newWiring = wiring.filter(
        (w) =>
          w.source_template_id !== nodeId && w.target_template_id !== nodeId,
      );
      setValue("wiring", newWiring);

      setSelectedTemplates((prev) => prev.filter((t) => t.id !== nodeId));
    },
    [watch, setValue, setSelectedTemplates],
  );

  // Clearing the name, or leaving the numbered one, goes back to the numbered name
  const handleTemplateRename = useCallback(
    (nodeId: string, name: string) => {
      const withLabel = (label: string | null) =>
        withNodeNames(
          selectedTemplates.map((t) => (t.id === nodeId ? { ...t, label } : t)),
        );
      const numbered = withLabel(null).find((t) => t.id === nodeId)?.name;
      const trimmed = name.trim();
      const label = trimmed && trimmed !== numbered ? trimmed : null;

      const renamed = withLabel(label);
      const taken = renamed.some(
        (t) => t.id !== nodeId && t.name === (label ?? numbered),
      );
      if (taken) {
        notify(
          `Another template on the canvas is already named "${label ?? numbered}".`,
          "warning",
        );
        return;
      }
      setSelectedTemplates(renamed);
    },
    [selectedTemplates, setSelectedTemplates],
  );

  // Ports per node id, as the canvas looks them up; external templates by template id
  const nodePorts = useMemo(() => {
    const result = { ...templatePorts };
    for (const t of selectedTemplates) {
      const ports = templatePorts[t.templateId];
      if (ports) result[t.id] = ports;
    }
    return result;
  }, [templatePorts, selectedTemplates]);

  return {
    buffer,
    setBuffer,
    selectedTemplates,
    setSelectedTemplates,
    templatePorts: nodePorts,
    currentWiring,
    missingParents,
    missingParentTemplates,
    fetchBatchPorts,
    prefillTemplates,
    handleTemplateAdd,
    handleTemplateRemove,
    handleTemplateRename,
    externalTemplates,
    setExternalTemplates,
    handleExternalTemplateAdd,
    handleExternalTemplateRemove,
    constants,
    setConstants,
    handleConstantAdd,
    handleConstantRemove,
    handleConstantUpdate,
    handleConstantDefaultValueUpdate,
  };
}
