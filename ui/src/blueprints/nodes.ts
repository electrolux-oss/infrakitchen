import { WiringRule } from "../common/components/viewers/Wiring/types";
import { randomUUID } from "../utils/uuid";

export interface GqlBlueprintNode {
  nodeId: string;
  templateId: string;
  label?: string | null;
}

/**
 * A copy of a template in a blueprint. On the canvas and the run page `id` is
 * the node id, so copies of one template are told apart; `templateId` is the
 * template itself. `name` is what is shown, see `withNodeNames`.
 */
export type NodeTemplate<T> = T & {
  templateId: string;
  templateName: string;
  /** Name set by the user; unset shows the numbered template name. */
  label?: string | null;
};

export const templateIdOf = (t: { id: string; templateId?: string }) =>
  t.templateId ?? t.id;

/** The first copy of a template uses the template id, so older blueprints keep their ids. */
export const newNodeId = (templateId: string, taken: Iterable<string>) =>
  new Set(taken).has(templateId) ? randomUUID() : templateId;

/**
 * Names the nodes as the server does in its messages and workflows: the label,
 * else the template name, numbered from the second copy on ("Redis (2)").
 */
export function withNodeNames<
  T extends { templateId: string; templateName: string; label?: string | null },
>(nodes: T[]): Array<T & { name: string }> {
  const seen = new Map<string, number>();
  return nodes.map((node) => {
    const index = (seen.get(node.templateId) ?? 0) + 1;
    seen.set(node.templateId, index);
    const numbered =
      index > 1 ? `${node.templateName} (${index})` : node.templateName;
    return { ...node, name: node.label || numbered };
  });
}

export function toNodeTemplates<T extends { id: string; name: string }>(
  nodes: GqlBlueprintNode[] | null | undefined,
  templates: T[],
): NodeTemplate<T>[] {
  const byId = new Map(templates.map((t) => [t.id, t]));
  const list = nodes?.length
    ? nodes
    : templates.map((t) => ({ nodeId: t.id, templateId: t.id, label: null }));
  return withNodeNames(
    list.flatMap((node) => {
      const template = byId.get(node.templateId);
      if (!template) return [];
      return [
        {
          ...template,
          id: node.nodeId,
          templateId: node.templateId,
          templateName: template.name,
          label: node.label ?? null,
        },
      ];
    }),
  );
}

export const toNodes = (
  templates: Array<{ id: string; templateId: string; label?: string | null }>,
): GqlBlueprintNode[] =>
  templates.map((t) => ({
    nodeId: t.id,
    templateId: t.templateId,
    label: t.label || null,
  }));

/** Saved wiring with node ids in place of template ids, as the canvas uses it. */
export const toNodeWiring = (rules: WiringRule[] | null | undefined) =>
  (rules ?? []).map(
    ({ source_node_id, target_node_id, ...rule }): WiringRule => ({
      ...rule,
      source_template_id: source_node_id ?? rule.source_template_id,
      target_template_id: target_node_id ?? rule.target_template_id,
    }),
  );

/** Canvas wiring back to template ids, with the node ids alongside. */
export function fromNodeWiring(
  rules: WiringRule[],
  templates: Array<{ id: string; templateId?: string }>,
): WiringRule[] {
  const templateOf = new Map(templates.map((t) => [t.id, templateIdOf(t)]));
  return rules.map((rule) => ({
    ...rule,
    source_node_id: rule.source_template_id,
    source_template_id:
      templateOf.get(rule.source_template_id) ?? rule.source_template_id,
    target_node_id: rule.target_template_id,
    target_template_id:
      templateOf.get(rule.target_template_id) ?? rule.target_template_id,
  }));
}
