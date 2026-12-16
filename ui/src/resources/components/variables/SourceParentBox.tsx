import { ReactNode } from "react";

export interface SourceReference {
  referenceTemplateId: string;
  inputConfigName: string;
  outputConfigName: string;
}

export interface TemplateAncestor {
  id: string;
  name: string;
  childId: string | null;
}

export interface GroupedReference extends SourceReference {
  sourceTemplateName?: string;
}

export const groupReferencesByParent = (
  references: SourceReference[],
  ancestors: TemplateAncestor[],
  parentTemplateIds: string[],
  schemaNames: Set<string> | null,
): Record<string, GroupedReference[]> => {
  const directParents = new Set(parentTemplateIds.map(String));
  const childrenOf = new Map<string, Set<string>>();
  const nameOf = new Map<string, string>();
  for (const ancestor of ancestors) {
    nameOf.set(String(ancestor.id), ancestor.name);
    if (!ancestor.childId) continue;
    const children = childrenOf.get(String(ancestor.id)) ?? new Set<string>();
    children.add(String(ancestor.childId));
    childrenOf.set(String(ancestor.id), children);
  }

  const directParentsBelow = (templateId: string) => {
    const found = new Set<string>();
    const seen = new Set<string>();
    const stack = [templateId];
    while (stack.length > 0) {
      const current = stack.pop() as string;
      if (seen.has(current)) continue;
      seen.add(current);
      for (const child of childrenOf.get(current) ?? []) {
        if (directParents.has(child)) found.add(child);
        else stack.push(child);
      }
    }
    return found;
  };

  const grouped: Record<string, GroupedReference[]> = {};
  for (const reference of references) {
    if (schemaNames && !schemaNames.has(reference.inputConfigName)) continue;
    const sourceId = String(reference.referenceTemplateId);
    if (directParents.has(sourceId)) {
      (grouped[sourceId] ??= []).push(reference);
      continue;
    }
    const [parentId] = [...directParentsBelow(sourceId)].sort();
    if (!parentId) continue;
    (grouped[parentId] ??= []).push({
      ...reference,
      sourceTemplateName: nameOf.get(sourceId),
    });
  }
  return grouped;
};

export const describeProvidedInputs = (references: GroupedReference[]) =>
  `Provides ${references
    .map((reference) =>
      reference.sourceTemplateName
        ? `${reference.inputConfigName} (from ${reference.sourceTemplateName}'s ${reference.outputConfigName} output, above it)`
        : reference.inputConfigName === reference.outputConfigName
          ? reference.inputConfigName
          : `${reference.inputConfigName} (from its ${reference.outputConfigName} output)`,
    )
    .join(", ")}.`;

export const SourceParentBox = ({
  templateName,
  references,
  picker,
  children,
}: {
  templateName: string;
  references: GroupedReference[];
  picker: ReactNode;
  children?: ReactNode;
}) => (
  <section
    aria-label={`Inputs from ${templateName}`}
    className="mb-4 rounded-surface border border-divider p-4"
  >
    <p className="m-0 text-subtitle2 font-semibold text-fg">{templateName}</p>
    <p className="m-0 mt-0.5 text-caption text-fg-muted">
      {describeProvidedInputs(references)}
    </p>
    <div className="mt-3 mb-4">{picker}</div>
    {children && <div className="[&>*:last-child]:mb-0">{children}</div>}
  </section>
);
