import { useCallback, useEffect, useState } from "react";

import { useForm } from "react-hook-form";

import { WiringRule } from "../../common/components/viewers/Wiring/types";
import { WiringCanvas } from "../../common/components/viewers/Wiring/WiringCanvas";
import { useConfig } from "../../common/context/ConfigContext";
import { useEntityProvider } from "../../common/context/EntityContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button } from "../../ui";
import { GqlBlueprint, UPDATE_BLUEPRINT_MUTATION } from "../graphql";
import { useBlueprintForm } from "../hooks/useBlueprintForm";
import {
  fromNodeWiring,
  toNodeTemplates,
  toNodes,
  toNodeWiring,
} from "../nodes";
import { BlueprintUpdateRequest } from "../types";

interface BlueprintWiringEditorProps {
  blueprint: GqlBlueprint;
  onClose: () => void;
}

/**
 * Inline editor for a blueprint's templates and wiring. Mirrors the canvas on
 * the standalone edit page but is embedded in the blueprint detail view and
 * persists changes via REST before refreshing the entity in place.
 */
export const BlueprintWiringEditor = ({
  blueprint,
  onClose,
}: BlueprintWiringEditorProps) => {
  const { ikApi } = useConfig();
  const { refreshEntity } = useEntityProvider();
  const [saving, setSaving] = useState(false);

  const { handleSubmit, setValue, watch, reset } =
    useForm<BlueprintUpdateRequest>({
      defaultValues: {
        name: "",
        description: "",
        externalTemplateIds: [],
        wiring: [],
        defaultVariables: {},
        configuration: {},
        labels: [],
      },
      mode: "onChange",
    });

  const form = useBlueprintForm({
    setValue: setValue as any,
    watch: watch as any,
  });

  // Initialise the form + canvas state from the current blueprint.
  useEffect(() => {
    const constantWires: WiringRule[] =
      blueprint.configuration?.constant_wires || [];
    const nodeTemplates = toNodeTemplates(blueprint.nodes, blueprint.templates);
    reset({
      name: blueprint.name,
      description: blueprint.description || "",
      wiring: toNodeWiring([...blueprint.wiring, ...constantWires]),
      defaultVariables: blueprint.defaultVariables || {},
      configuration: blueprint.configuration,
      labels: blueprint.labels || [],
    });

    form.setSelectedTemplates(nodeTemplates);

    const extTemplates = blueprint.externalTemplates || [];
    if (extTemplates.length > 0) {
      form.setExternalTemplates(extTemplates);
    }

    const savedConstants = blueprint.configuration?.constants || [];
    if (savedConstants.length > 0) {
      form.setConstants(savedConstants);
    }

    const allIds = [
      ...blueprint.templates.map((t) => t.id),
      ...extTemplates.map((ext: { id: string }) => ext.id),
    ];
    if (allIds.length > 0) {
      form.fetchBatchPorts(
        blueprint.templates.map((t) => t.id),
        {
          extraSourceIds: new Set(
            extTemplates.map((ext: { id: string }) => ext.id),
          ),
          skipAutoWire: true, // Use saved wiring
        },
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [blueprint.id, reset]);

  const onSubmit = useCallback(
    async (data: BlueprintUpdateRequest) => {
      // Separate constant wires from template wires (backend validates UUIDs in wiring)
      const constantIds = new Set(form.constants.map((c) => c.id));
      const allWiring = data.wiring || [];
      const templateWiring = allWiring.filter(
        (w) => !constantIds.has(w.source_template_id),
      );
      const constantWiring = allWiring.filter((w) =>
        constantIds.has(w.source_template_id),
      );
      const input = {
        name: data.name,
        description: data.description,
        nodes: toNodes(form.selectedTemplates),
        externalTemplateIds: form.externalTemplates.map((t) => t.id),
        wiring: fromNodeWiring(templateWiring, form.selectedTemplates),
        defaultVariables: data.defaultVariables,
        configuration: {
          ...data.configuration,
          constants: form.constants,
          constant_wires: fromNodeWiring(
            constantWiring,
            form.selectedTemplates,
          ),
        },
        labels: data.labels,
      };

      setSaving(true);
      try {
        const response = await ikApi.graphqlRequest<{
          updateBlueprint: { id: string };
        }>(UPDATE_BLUEPRINT_MUTATION, {
          id: blueprint.id,
          input,
        });
        if (response.updateBlueprint.id) {
          notify("Blueprint updated successfully", "success");
          refreshEntity?.();
          onClose();
        }
      } catch (error: any) {
        notifyError(error);
      } finally {
        setSaving(false);
      }
    },
    [
      ikApi,
      blueprint.id,
      form.externalTemplates,
      form.constants,
      form.selectedTemplates,
      refreshEntity,
      onClose,
    ],
  );

  return (
    <div className="flex flex-col gap-4">
      <WiringCanvas
        className="h-[70vh] min-h-[520px]"
        selectedTemplates={form.selectedTemplates}
        wiring={form.currentWiring}
        onWiringChange={(newWiring: WiringRule[]) =>
          setValue("wiring", newWiring)
        }
        templatePorts={form.templatePorts}
        onTemplateAdd={form.handleTemplateAdd}
        onTemplateRemove={form.handleTemplateRemove}
        onTemplateRename={form.handleTemplateRename}
        externalTemplates={form.externalTemplates}
        onExternalTemplateAdd={form.handleExternalTemplateAdd}
        onExternalTemplateRemove={form.handleExternalTemplateRemove}
        constants={form.constants}
        onConstantAdd={form.handleConstantAdd}
        onConstantRemove={form.handleConstantRemove}
        onConstantUpdate={form.handleConstantUpdate}
        onConstantDefaultValueUpdate={form.handleConstantDefaultValueUpdate}
        missingParentTemplates={form.missingParentTemplates}
      />
      <div className="flex justify-end gap-2">
        <Button onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button
          variant="contained"
          onClick={handleSubmit(onSubmit)}
          disabled={saving}
        >
          Save
        </Button>
      </div>
    </div>
  );
};
