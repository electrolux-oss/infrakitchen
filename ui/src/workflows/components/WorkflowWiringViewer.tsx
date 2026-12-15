import { useMemo } from "react";

import { toNodeWiring } from "../../blueprints/nodes";
import {
  GenericStep,
  WiringRule,
} from "../../common/components/viewers/Wiring/types";
import { WiringDiagram } from "../../common/components/viewers/Wiring/WiringDiagram";
import { GqlWorkflowStep } from "../graphql";

export interface WorkflowWiringViewerProps {
  wiring: WiringRule[];
  steps: GqlWorkflowStep[];
  height?: number;
}

/**
 * The shared WiringDiagram consumes the snake_case GenericStep shape. Map the
 * camelCase workflow steps to that shape at this boundary so the shared viewer
 * (also used by blueprints) stays unchanged.
 */
function toGenericStep(step: GqlWorkflowStep): GenericStep {
  return {
    id: step.id,
    // Steps of copies of a template are told apart by their blueprint node
    template_id: step.nodeId ?? step.template?.id,
    template: step.template,
    resource_id: step.resource?.id,
    resource: step.resource,
    position: step.position,
    status: step.status,
    error_message: step.errorMessage,
    resolved_variables: step.resolvedVariables,
    started_at: step.startedAt,
    completed_at: step.completedAt,
  };
}

export const WorkflowWiringViewer = ({
  wiring,
  steps,
  height = 500,
}: WorkflowWiringViewerProps) => {
  const genericSteps = useMemo(() => steps.map(toGenericStep), [steps]);

  // Named as the blueprint named the node when the workflow was created
  const templates = useMemo(
    () =>
      steps.flatMap((s) =>
        s.template
          ? [
              {
                ...s.template,
                id: s.nodeId ?? s.template.id,
                name: s.nodeLabel ?? s.template.name,
              },
            ]
          : [],
      ),
    [steps],
  );

  const externalTemplates = useMemo(() => {
    const byTemplateId = new Map<
      string,
      {
        id: string;
        name: string;
        resource: NonNullable<GqlWorkflowStep["parentResourceIds"]>[number];
      }
    >();

    for (const resource of steps.flatMap((s) => s.parentResourceIds ?? [])) {
      const template = resource.template!;
      if (!byTemplateId.has(template.id)) {
        byTemplateId.set(template.id, {
          id: template.id,
          name: template.name,
          resource,
        });
      }
    }

    return [...byTemplateId.values()];
  }, [steps]);

  return (
    <WiringDiagram
      templates={templates}
      externalTemplates={externalTemplates}
      wiring={toNodeWiring(wiring)}
      steps={genericSteps}
      height={height}
      allowFullscreen
    />
  );
};
