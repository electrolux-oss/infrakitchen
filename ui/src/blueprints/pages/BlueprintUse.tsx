import {
  Fragment,
  ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useForm, useWatch } from "react-hook-form";
import { useNavigate, useParams } from "react-router";

import { PropertyCard } from "../../common/components/cards/PropertyCard";
import { InlineCode } from "../../common/components/code/InlineCode";
import { VariableCard } from "../../common/components/fields/VariableCard";
import ArrayReferenceInput from "../../common/components/inputs/ArrayReferenceInput";
import { ReferenceContent } from "../../common/components/inputs/referenceContent";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import {
  WiringRule,
  WiringTargetType,
} from "../../common/components/viewers/Wiring/types";
import { useConfig } from "../../common/context/ConfigContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import PageContainer from "../../common/PageContainer";
import { HeroExclamationCircleIcon } from "../../icons";
import {
  HeroChevronDownIcon,
  HeroLinkIcon,
  HeroCodeBracketIcon,
  HeroEyeIcon,
  HeroHashtagIcon,
  HeroLanguageIcon,
  HeroEyeSlashIcon,
} from "../../icons";
import { ResourceVariableRow } from "../../resources/components/variables/ResourceVariablesForm";
import { ResourceVariableSchema } from "../../resources/types";
import { GqlTemplateShort } from "../../templates/graphql";
import { IkEntity } from "../../types";
import {
  Autocomplete,
  Alert,
  AlertTitle,
  StepNumber,
  Spinner,
  Button,
  Tooltip,
  TextField,
  Accordion,
  AccordionDetails,
  AccordionSummary,
} from "../../ui";
import { Label } from "../../ui/Label";
import { cn } from "../../utils/cn";
import { GqlWorkflow } from "../../workflows/graphql";
import {
  BLUEPRINT_USE_QUERY,
  BLUEPRINT_USE_SOURCE_CODE_VERSIONS_QUERY,
  BLUEPRINT_USE_VARIABLE_SCHEMA_QUERY,
  CREATE_BLUEPRINT_WORKFLOW_MUTATION,
  GqlBlueprintResourceVariableSchema,
  GqlBlueprintUse,
  BlueprintWorkflowCreateMutationInput,
} from "../graphql";
import { templateIdOf, toNodeTemplates, toNodeWiring } from "../nodes";

interface BlueprintUseFormValues {
  integrationIds: string[];
  storageId: string | null;
  workspaceId: string | null;
  secretIds: string[];
  selectedScv: Record<string, string>;
  variableValues: Record<string, Record<string, any>>;
  /** Required dependency config values: templateId -> name -> value */
  configValues: Record<string, Record<string, string>>;
  parentSelections: Record<string, Record<string, string[]>>;
  constantValues: Record<string, string>;
  /** Resource name pattern per node the user edited; the others use the naming convention */
  resourceNames: Record<string, string>;
}

interface WiredInfo {
  sourceTemplateName: string;
  sourceOutput: string;
  /** True when this is a constant->input wire */
  isConstantWire: boolean;
  /** The constant ID (only set for constant wires) */
  constantId?: string;
}

function computeWiredVariables(
  wiring: WiringRule[],
  templates: Array<{ id: string; name: string }>,
  constants: Array<{ id: string; name: string }> = [],
  targetType: WiringTargetType = "variable",
): Record<string, Record<string, WiredInfo>> {
  const nameMap = new Map(templates.map((t) => [t.id, t.name]));
  const constantMap = new Map(constants.map((c) => [c.id, c]));
  const result: Record<string, Record<string, WiredInfo>> = {};
  for (const w of wiring) {
    if ((w.target_type ?? "variable") !== targetType) continue;
    if (!result[w.target_template_id]) result[w.target_template_id] = {};
    const constant = constantMap.get(w.source_template_id);
    const isConstantWire = !!constant;
    result[w.target_template_id][w.target_variable] = {
      sourceTemplateName: isConstantWire
        ? constant.name || "Constant"
        : nameMap.get(w.source_template_id) || "Unknown",
      sourceOutput: isConstantWire ? constant.name || "value" : w.source_output,
      isConstantWire,
      constantId: isConstantWire ? constant.id : undefined,
    };
  }
  return result;
}

const namingConventionOf = (template: {
  configuration?: Record<string, any> | null;
}): string => template.configuration?.naming_convention ?? "";

/** The resource name pattern of a node: as the user edited it, else the naming convention. */
const resourceNameOf = (
  template: { id: string; configuration?: Record<string, any> | null },
  resourceNames: Record<string, string>,
): string =>
  (resourceNames[template.id] ?? namingConventionOf(template)).trim();

function isEmptyValue(value: unknown): boolean {
  return (
    value === undefined ||
    value === null ||
    (typeof value === "string" && value.trim() === "")
  );
}

function requiredConfigsOf(template: {
  configuration?: Record<string, any> | null;
}): string[] {
  // template configuration is a raw JSON field, so its keys are snake_case
  return template.configuration?.required_configuration_variables ?? [];
}

function computeMissingParents(
  templates: Array<{ id: string; parents: GqlTemplateShort[] }>,
  blueprintTemplateIds: Set<string>,
): Record<string, GqlTemplateShort[]> {
  const result: Record<string, GqlTemplateShort[]> = {};
  for (const t of templates) {
    const missing = (t.parents || []).filter(
      (p) => !blueprintTemplateIds.has(p.id),
    );
    if (missing.length > 0) result[t.id] = missing;
  }
  return result;
}

const BoldList = ({ names }: { names: string[] }) => (
  <>
    {names.map((name, i) => (
      <Fragment key={name}>
        {i > 0 && ", "}
        <span className="font-semibold">{name}</span>
      </Fragment>
    ))}
  </>
);

const BlockersAlert = ({ items }: { items: ReactNode[] }) =>
  items.length > 0 ? (
    <Alert className="w-full max-w-xl" severity="warning">
      <AlertTitle>Complete these to create the resources</AlertTitle>
      <ul className="m-0 list-disc pl-4">
        {items.map((item, i) => (
          // eslint-disable-next-line @eslint-react/no-array-index-key -- blockers are plain messages with no identity
          <li key={i}>{item}</li>
        ))}
      </ul>
    </Alert>
  ) : null;

const scvLabel = (opt: IkEntity): string =>
  opt.identifier || opt.sourceCodeVersion || opt.sourceCodeBranch || opt.id;

export const BlueprintUsePage = () => {
  const { blueprint_id } = useParams();
  const { ikApi, linkPrefix } = useConfig();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [blueprint, setBlueprint] = useState<GqlBlueprintUse | null>(null);
  const [scvsByTemplate, setScvsByTemplate] = useState<
    Record<string, IkEntity[]>
  >({});
  const [variableSchemas, setVariableSchemas] = useState<
    Record<string, ResourceVariableSchema[]>
  >({});

  const [hideDefaults, setHideDefaults] = useState(true);

  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );

  const { control, handleSubmit, setValue, getValues } =
    useForm<BlueprintUseFormValues>({
      defaultValues: {
        integrationIds: [],
        storageId: null,
        workspaceId: null,
        secretIds: [],
        selectedScv: {},
        variableValues: {},
        configValues: {},
        parentSelections: {},
        constantValues: {},
        resourceNames: {},
      },
      mode: "onChange",
    });

  const integrationIds = useWatch({ control, name: "integrationIds" });
  const storageId = useWatch({ control, name: "storageId" });
  const workspaceId = useWatch({ control, name: "workspaceId" });
  const secretIds = useWatch({ control, name: "secretIds" });
  const selectedScv = useWatch({ control, name: "selectedScv" });
  const parentSelections = useWatch({ control, name: "parentSelections" });
  const constantValues = useWatch({ control, name: "constantValues" });
  const variableValues = useWatch({ control, name: "variableValues" });
  const configValues = useWatch({ control, name: "configValues" });
  const resourceNames = useWatch({ control, name: "resourceNames" });

  useEffect(() => {
    if (!blueprint_id) return;
    setLoading(true);
    setError(null);
    ikApi
      .graphqlRequest<{ blueprint: GqlBlueprintUse | null }>(
        BLUEPRINT_USE_QUERY,
        { id: blueprint_id },
      )
      .then((result) => {
        if (!result.blueprint) {
          setError("Blueprint not found");
          return;
        }
        // Keyed by node id from here on, so copies of a template stay apart
        const bp = result.blueprint;
        setBlueprint({
          ...bp,
          templates: toNodeTemplates(bp.nodes, bp.templates),
          wiring: toNodeWiring(bp.wiring),
          configuration: {
            ...bp.configuration,
            constant_wires: toNodeWiring(bp.configuration?.constant_wires),
          },
        });
      })
      .catch((e: any) => setError(e.message || "Failed to load blueprint"))
      .finally(() => setLoading(false));
  }, [blueprint_id, ikApi]);

  // Load variable schemas when SCVs are selected
  useEffect(() => {
    if (Object.keys(selectedScv).length === 0) return;

    const load = async () => {
      const schemas: Record<string, ResourceVariableSchema[]> = {};
      const defaults: Record<string, Record<string, any>> = {};
      // Collect all parent resource IDs across templates to pass to the schema endpoint for proper default resolution
      // based on SCV references.
      const parentIds = new Set<string>();
      Object.values(parentSelections).forEach((parents) => {
        Object.values(parents).forEach((ids) =>
          ids.forEach((id) => parentIds.add(id)),
        );
      });

      await Promise.all(
        Object.entries(selectedScv).map(async ([templateId, scvId]) => {
          if (!scvId) return;
          try {
            const response = await ikApi.graphqlRequest<{
              resourceVariableSchema: GqlBlueprintResourceVariableSchema[];
            }>(BLUEPRINT_USE_VARIABLE_SCHEMA_QUERY, {
              sourceCodeVersionId: scvId,
              parentResourceIds: Array.from(parentIds),
            });
            const schema = (response.resourceVariableSchema || []).map(
              (variable) => ({
                ...variable,
                description: variable.description || "",
              }),
            );
            schemas[templateId] = schema.sort((a, b) => {
              if (a.required !== b.required) return b.required ? 1 : -1;
              return a.index - b.index;
            });
            defaults[templateId] = {};
            for (const v of schema) {
              if (v.value !== null && v.value !== undefined) {
                defaults[templateId][v.name] = v.value;
              }
            }
          } catch {
            schemas[templateId] = [];
            defaults[templateId] = {};
          }
        }),
      );

      setVariableSchemas(schemas);
      const prev = getValues("variableValues");
      const merged = { ...prev };
      for (const [k, v] of Object.entries(defaults)) {
        merged[k] = { ...(merged[k] || {}), ...v };
      }
      setValue("variableValues", merged);
    };

    load();
  }, [selectedScv, parentSelections, ikApi, setValue, getValues]);

  const blueprintTemplateIds = useMemo(
    () => new Set(blueprint?.templates?.map(templateIdOf) || []),
    [blueprint],
  );

  // External templates mark which parent templates are expected inputs.
  const externalTemplates = useMemo(
    () => blueprint?.externalTemplates || [],
    [blueprint],
  );

  // Constant blocks from blueprint configuration
  const constantBlocks = useMemo(
    () =>
      (blueprint?.configuration?.constants || []) as Array<{
        id: string;
        name: string;
        type?: "string" | "number";
        defaultValue?: string;
      }>,
    [blueprint],
  );

  // Entered value per constant, falling back to the blueprint default.
  const effectiveConstants = useMemo(
    () =>
      Object.fromEntries(
        constantBlocks.map((c) => [
          c.id,
          constantValues[c.id] ?? c.defaultValue ?? "",
        ]),
      ) as Record<string, string>,
    [constantBlocks, constantValues],
  );

  // Constant wires stored separately from template wiring
  const constantWires = useMemo(
    () => (blueprint?.configuration?.constant_wires || []) as WiringRule[],
    [blueprint],
  );

  const wiredVariables = useMemo(
    () =>
      blueprint
        ? computeWiredVariables(
            [...blueprint.wiring, ...constantWires],
            [...(blueprint.templates || []), ...externalTemplates],
            constantBlocks,
          )
        : {},
    [blueprint, constantWires, externalTemplates, constantBlocks],
  );

  const wiredConfigs = useMemo(
    () =>
      blueprint
        ? computeWiredVariables(
            [...blueprint.wiring, ...constantWires],
            [...(blueprint.templates || []), ...externalTemplates],
            constantBlocks,
            "dependency_config",
          )
        : {},
    [blueprint, constantWires, externalTemplates, constantBlocks],
  );

  const missingParents = useMemo(
    () =>
      blueprint
        ? computeMissingParents(blueprint.templates, blueprintTemplateIds)
        : {},
    [blueprint, blueprintTemplateIds],
  );

  // Whether all required parents have been selected
  const allParentsResolved = useMemo(() => {
    if (!blueprint) return false;
    return !Object.entries(missingParents).some(([templateId, parents]) =>
      parents.some(
        (p) => (parentSelections[templateId]?.[p.id] || []).length === 0,
      ),
    );
  }, [blueprint, missingParents, parentSelections]);

  // All constants declared in the blueprint must be filled in by the user.
  const allConstantsFilled = useMemo(
    () =>
      constantBlocks.every(
        (c) => String(effectiveConstants[c.id]).trim() !== "",
      ),
    [constantBlocks, effectiveConstants],
  );

  // Every required, user-editable, non-wired variable must have a value
  // (either a schema default or a user-provided override).
  // Required, user-editable variables left empty, per template; the value is
  // the one the field shows (user input, else the schema default)
  const missingVariables = useMemo(() => {
    const result: Record<string, Set<string>> = {};
    for (const t of blueprint?.templates || []) {
      const wired = wiredVariables[t.id] || {};
      const values = variableValues[t.id] || {};
      result[t.id] = new Set(
        (variableSchemas[t.id] || [])
          .filter(
            (v) =>
              v.required &&
              !v.restricted &&
              !v.sensitive &&
              !wired[v.name] && // value supplied by wiring/constant
              isEmptyValue(values[v.name] ?? v.value),
          )
          .map((v) => v.name),
      );
    }
    return result;
  }, [blueprint, variableSchemas, wiredVariables, variableValues]);

  const allRequiredVariablesFilled = useMemo(
    () =>
      !!blueprint &&
      Object.values(missingVariables).every((names) => names.size === 0),
    [blueprint, missingVariables],
  );

  // Every required dependency config must be wired, set by a constant or entered
  const missingConfigs = useMemo(() => {
    const result: Record<string, Set<string>> = {};
    for (const t of blueprint?.templates || []) {
      result[t.id] = new Set(
        requiredConfigsOf(t).filter(
          (name) =>
            !wiredConfigs[t.id]?.[name] &&
            isEmptyValue(configValues[t.id]?.[name]),
        ),
      );
    }
    return result;
  }, [blueprint, wiredConfigs, configValues]);

  const allRequiredConfigsFilled = useMemo(
    () => Object.values(missingConfigs).every((names) => names.size === 0),
    [missingConfigs],
  );

  const handleConfigChange = useCallback(
    (templateId: string, name: string, value: string) => {
      const prev = getValues("configValues");
      setValue("configValues", {
        ...prev,
        [templateId]: { ...(prev[templateId] || {}), [name]: value },
      });
    },
    [getValues, setValue],
  );

  // Load SCVs only after all required parents are selected
  useEffect(() => {
    if (!blueprint || blueprint.templates?.length === 0 || !allParentsResolved)
      return;

    const load = async () => {
      try {
        const nodes = blueprint.templates || [];
        const scvResult = await ikApi.graphqlRequest<{
          sourceCodeVersions: IkEntity[];
        }>(BLUEPRINT_USE_SOURCE_CODE_VERSIONS_QUERY, {
          filter: { template_id: [...new Set(nodes.map(templateIdOf))] },
          sort: ["updated_at", "DESC"],
          range: [0, 500],
        });

        // Per node id: copies of a template may use different versions
        const templateIds = nodes.map((t) => t.id);
        const scvsMap: Record<string, IkEntity[]> = {};
        const scvSelections: Record<string, string> = {};
        for (const t of nodes) {
          scvsMap[t.id] = (scvResult.sourceCodeVersions || []).filter(
            (scv) => scv.template?.id === templateIdOf(t),
          );
        }
        for (const tid of templateIds) {
          if (scvsMap[tid].length > 0) {
            const defaultScv = scvsMap[tid].find(
              (s) => s.status !== "disabled",
            )?.id;
            if (defaultScv) {
              scvSelections[tid] = defaultScv;
            }
          }
        }

        setScvsByTemplate(scvsMap);
        setValue("selectedScv", scvSelections);
      } catch (e: any) {
        notifyError(e);
      }
    };

    load();
  }, [blueprint, ikApi, allParentsResolved, setValue]);

  // Unique parent templates that need resource selection (deduped)
  const uniqueParentTemplates = useMemo(() => {
    const map = new Map<string, GqlTemplateShort>();
    // From external templates configuration
    for (const ext of externalTemplates) {
      map.set(ext.id, ext);
    }
    // From computed missing parents
    for (const parents of Object.values(missingParents)) {
      for (const p of parents) {
        if (!map.has(p.id)) map.set(p.id, p);
      }
    }
    return Array.from(map.values());
  }, [externalTemplates, missingParents]);

  // The backend requires integrations on a child when a parent resource has them
  const parentsHaveIntegrations = useMemo(() => {
    const selectedIds = new Set(
      Object.values(parentSelections).flatMap((sel) =>
        Object.values(sel).flat(),
      ),
    );
    return uniqueParentTemplates.some((parent) => {
      const options = buffer[`parent_global_${parent.id}`];
      return (
        Array.isArray(options) &&
        options.some(
          (r) => selectedIds.has(r.id) && (r.integrationIds?.length ?? 0) > 0,
        )
      );
    });
  }, [parentSelections, uniqueParentTemplates, buffer]);

  // Integrations are optional unless a template allows only specific providers
  // or a selected parent resource has integrations
  const integrationRequired = useMemo(
    () =>
      parentsHaveIntegrations ||
      (blueprint?.templates || []).some(
        (t) =>
          (t.configuration?.allowed_provider_integration_types?.length ?? 0) >
          0,
      ),
    [blueprint, parentsHaveIntegrations],
  );

  // postgresql storages can always be used, cloud storages only with the resource integrations;
  // the backend is accessed with the storage integration
  const filterStorage = useMemo(
    () =>
      integrationIds.length > 0
        ? {
            or: [
              { integration_id: integrationIds },
              { storage_provider: "postgresql" },
            ],
          }
        : { storage_provider: "postgresql" },
    [integrationIds],
  );

  const handleVariableChange = useCallback(
    (templateId: string, varName: string, eventOrValue: any) => {
      const value =
        eventOrValue?.target !== undefined
          ? eventOrValue.target.type === "checkbox"
            ? eventOrValue.target.checked
            : eventOrValue.target.value
          : eventOrValue;
      const prev = getValues("variableValues");
      const next = {
        ...prev,
        [templateId]: { ...(prev[templateId] || {}), [varName]: value },
      };

      setValue("variableValues", next);
    },
    [getValues, setValue],
  );

  const handleParentSelection = useCallback(
    (parentTemplateId: string, resourceIds: string[]) => {
      const prev = getValues("parentSelections");
      const next = { ...prev };

      // Apply to all templates that have this parent missing
      for (const [templateId, parents] of Object.entries(missingParents)) {
        if (parents.some((p) => p.id === parentTemplateId)) {
          next[templateId] = {
            ...(next[templateId] || {}),
            [parentTemplateId]: resourceIds,
          };
        }
      }

      setValue("parentSelections", next);
    },
    [missingParents, getValues, setValue],
  );

  const handleScvChange = useCallback(
    (templateId: string, scvId: string | null) => {
      const prev = getValues("selectedScv");
      if (!scvId) {
        const next = { ...prev };
        delete next[templateId];
        setValue("selectedScv", next);
      } else {
        setValue("selectedScv", { ...prev, [templateId]: scvId });
      }
      // Reset variable values for this template on SCV change
      const prevVars = getValues("variableValues");
      setValue("variableValues", { ...prevVars, [templateId]: {} });
    },
    [getValues, setValue],
  );

  const onSubmit = useCallback(
    async (data: BlueprintUseFormValues) => {
      if (!blueprint) return;
      setSubmitting(true);
      try {
        // Build variable_overrides: templateId -> { varName: value }
        const variable_overrides: Record<string, Record<string, any>> = {};
        for (const [templateId, vars] of Object.entries(data.variableValues)) {
          variable_overrides[templateId] = {};
          for (const [varName, value] of Object.entries(vars)) {
            if (value !== null && value !== undefined && value !== "") {
              variable_overrides[templateId][varName] = value;
            }
          }
        }

        // Include constant-wired values from user-entered constant values
        for (const [templateId, wiredVars] of Object.entries(wiredVariables)) {
          for (const [varName, info] of Object.entries(wiredVars)) {
            if (info.isConstantWire && info.constantId) {
              const val = effectiveConstants[info.constantId];
              if (val !== undefined && val !== "") {
                if (!variable_overrides[templateId]) {
                  variable_overrides[templateId] = {};
                }
                variable_overrides[templateId][varName] = val;
              }
            }
          }
        }

        // Build dependency_config_overrides: templateId -> { name: value }
        const dependency_config_overrides: Record<
          string,
          Record<string, string>
        > = {};
        for (const [templateId, configs] of Object.entries(data.configValues)) {
          for (const [name, value] of Object.entries(configs)) {
            if (value?.trim()) {
              dependency_config_overrides[templateId] = {
                ...(dependency_config_overrides[templateId] || {}),
                [name]: value,
              };
            }
          }
        }
        for (const [templateId, wiredCfg] of Object.entries(wiredConfigs)) {
          for (const [name, info] of Object.entries(wiredCfg)) {
            const val = info.constantId
              ? effectiveConstants[info.constantId]
              : undefined;
            if (info.isConstantWire && val !== undefined && val !== "") {
              dependency_config_overrides[templateId] = {
                ...(dependency_config_overrides[templateId] || {}),
                [name]: String(val),
              };
            }
          }
        }

        // Build parent_overrides: templateId -> [resourceIds]
        const parent_overrides: Record<string, string[]> = {};
        for (const [templateId, parents] of Object.entries(
          data.parentSelections,
        )) {
          const allIds = Object.values(parents).flat();
          if (allIds.length > 0) parent_overrides[templateId] = allIds;
        }

        const name_overrides: Record<string, string> = {};
        for (const t of blueprint.templates) {
          const name = resourceNameOf(t, data.resourceNames);
          if (name && name !== namingConventionOf(t)) {
            name_overrides[t.id] = name;
          }
        }

        const response = await ikApi.graphqlRequest<{
          createBlueprintWorkflow: GqlWorkflow;
        }>(CREATE_BLUEPRINT_WORKFLOW_MUTATION, {
          id: blueprint_id,
          input: {
            variableOverrides: variable_overrides,
            dependencyConfigOverrides: dependency_config_overrides,
            integrationIds: data.integrationIds,
            storageId: data.storageId,
            workspaceId: data.workspaceId,
            secretIds: data.secretIds,
            sourceCodeVersionOverrides: data.selectedScv,
            parentOverrides: parent_overrides,
            nameOverrides: name_overrides,
          } satisfies BlueprintWorkflowCreateMutationInput,
        });

        notify("Workflow was created", "success");
        navigate(
          `${linkPrefix}workflows/${response.createBlueprintWorkflow.id}`,
        );
      } catch (e: any) {
        notifyError(e);
      } finally {
        setSubmitting(false);
      }
    },
    [
      blueprint,
      blueprint_id,
      effectiveConstants,
      wiredVariables,
      wiredConfigs,
      ikApi,
      navigate,
      linkPrefix,
    ],
  );

  if (loading) {
    return (
      <PageContainer title="Use Blueprint">
        <div className="flex h-75 items-center justify-center">
          <Spinner />
        </div>
      </PageContainer>
    );
  }

  if (error || !blueprint) {
    return (
      <PageContainer title="Use Blueprint">
        <Alert className="w-full" severity="error">
          {error || "Blueprint not found"}
        </Alert>
      </PageContainer>
    );
  }

  // Abstract templates have no source code version
  const hasAllScvs = blueprint.templates?.every(
    (t) => t.abstract || selectedScv[t.id],
  );
  const hasAllNames = blueprint.templates?.every((t) =>
    resourceNameOf(t, resourceNames),
  );
  const canSubmit =
    !submitting &&
    allParentsResolved &&
    hasAllScvs &&
    hasAllNames &&
    !!storageId &&
    (!integrationRequired || integrationIds.length > 0) &&
    allConstantsFilled &&
    allRequiredConfigsFilled &&
    allRequiredVariablesFilled;

  const templateNames = (ids: string[]) => (
    <BoldList
      names={(blueprint.templates || [])
        .filter((t) => ids.includes(t.id))
        .map((t) => t.name)}
    />
  );
  const withMissing = (map: Record<string, Set<string>>) =>
    Object.keys(map).filter((id) => map[id].size > 0);

  /* eslint-disable @eslint-react/no-missing-key --
     list items; BlockersAlert keys each entry when it renders them. */
  const blockers: ReactNode[] = [
    !allParentsResolved &&
      "Select existing resources for the required parent templates",
    !hasAllScvs && (
      <>
        Choose a template version for{" "}
        {templateNames(
          (blueprint.templates || [])
            .filter((t) => !t.abstract && !selectedScv[t.id])
            .map((t) => t.id),
        )}
      </>
    ),
    !hasAllNames && (
      <>
        Enter a resource name for{" "}
        {templateNames(
          (blueprint.templates || [])
            .filter((t) => !resourceNameOf(t, resourceNames))
            .map((t) => t.id),
        )}
      </>
    ),
    !storageId && "Select a storage",
    integrationRequired &&
      integrationIds.length === 0 &&
      "Select an integration",
    !allConstantsFilled && (
      <>
        Enter a value for{" "}
        {constantBlocks
          .filter((c) => String(effectiveConstants[c.id]).trim() === "")
          .map((c, i) => (
            <Fragment key={c.id}>
              {i > 0 && ", "}
              <InlineCode disableCopy>{c.name}</InlineCode>
            </Fragment>
          ))}
      </>
    ),
    !allRequiredConfigsFilled && (
      <>
        Fill in the required dependency configs of{" "}
        {templateNames(withMissing(missingConfigs))}
      </>
    ),
    !allRequiredVariablesFilled && (
      <>
        Fill in the required input variables of{" "}
        {templateNames(withMissing(missingVariables))}
      </>
    ),
  ].filter(Boolean);
  /* eslint-enable @eslint-react/no-missing-key */

  return (
    <PageContainer
      title={`Use Blueprint: ${blueprint.name}`}
      bottomActions={
        <div className="flex flex-col items-center gap-2">
          <BlockersAlert items={blockers} />
          <div className="flex gap-4">
            <Button
              onClick={() =>
                navigate(`${linkPrefix}blueprints/${blueprint_id}`)
              }
            >
              Cancel
            </Button>
            <Button
              variant="contained"
              onClick={handleSubmit(onSubmit)}
              disabled={!canSubmit}
            >
              {submitting ? "Creating…" : "Create"}
            </Button>
          </div>
        </div>
      }
    >
      {!allParentsResolved && uniqueParentTemplates.length > 0 && (
        <Alert className="mb-4" severity="warning">
          Some templates require parent resources that are not included in this
          blueprint. Please select existing resources for all required parents
          to continue.
        </Alert>
      )}
      {allParentsResolved && hasAllScvs && !allRequiredVariablesFilled && (
        <Alert className="mb-4" severity="warning">
          Some required input variables are empty. Fill them in to create
          resources.
        </Alert>
      )}
      <PropertyCard title="General Configuration">
        <div>
          <ArrayReferenceInput
            ikApi={ikApi}
            entity_name="integrations"
            filter={{
              integration_type: "cloud",
              integration_provider__not_eq: "postgresql",
            }}
            showFields={["integrationProvider", "name"]}
            buffer={buffer}
            setBuffer={setBuffer}
            error={integrationRequired && integrationIds.length === 0}
            helpertext={
              integrationRequired
                ? "Integrations are required by the blueprint templates or selected parent resources"
                : "Select cloud integrations for the resources (optional)"
            }
            value={integrationIds}
            label="Cloud Integrations"
            required={integrationRequired}
            multiple
            fullWidth
            onChange={(ids: string[]) => setValue("integrationIds", ids)}
          />

          <ArrayReferenceInput
            ikApi={ikApi}
            entity_name="secrets"
            showFields={["name", "secret_provider"]}
            buffer={buffer}
            setBuffer={setBuffer}
            error={false}
            helpertext="Select secrets for the resources"
            value={secretIds}
            label="Secrets"
            multiple
            fullWidth
            onChange={(ids: string[]) => setValue("secretIds", ids)}
          />

          <ReferenceInput
            ikApi={ikApi}
            entity_name="storages"
            buffer={buffer}
            showFields={["name", "storageProvider"]}
            fields={["name", "storageProvider", "state"]}
            getOptionDisabled={(option: IkEntity) =>
              option.state !== "PROVISIONED"
            }
            setBuffer={setBuffer}
            error={false}
            helpertext="Select storage for TF state"
            filter={filterStorage}
            value={storageId}
            label="Storage for TF State"
            required
            onChange={(val: string | null) => setValue("storageId", val)}
          />

          {/* Parent resource selectors */}
          {uniqueParentTemplates.map((parent) => {
            // Get current selection from any template that has this parent
            const currentValue =
              Object.values(parentSelections).find(
                (sel) => sel[parent.id]?.length > 0,
              )?.[parent.id] || [];

            return (
              <ArrayReferenceInput
                key={parent.id}
                ikApi={ikApi}
                entity_name="resources"
                bufferKey={`parent_global_${parent.id}`}
                buffer={buffer}
                setBuffer={setBuffer}
                showFields={["template.name", "name"]}
                fields={[
                  "name",
                  "template.id",
                  "template.name",
                  "integration_ids.id",
                  "integration_ids.name",
                  "storage.id",
                  "storage.name",
                  "workspace.id",
                  "workspace.name",
                  "secret_ids.id",
                  "secret_ids.name",
                  "id",
                ]}
                error={false}
                helpertext={`Select existing "${parent.name}" resources as parent`}
                filter={{
                  template_id: [parent.id],
                  ...(!parent.abstract && integrationIds.length > 0
                    ? { integration_ids__any: integrationIds }
                    : {}),
                }}
                value={currentValue}
                label={`Parent: ${parent.name}`}
                required
                multiple
                fullWidth
                onChange={(ids: string[]) =>
                  handleParentSelection(parent.id, ids)
                }
              />
            );
          })}
          <ReferenceInput
            ikApi={ikApi}
            entity_name="workspaces"
            buffer={buffer}
            showFields={["name", "workspace_provider"]}
            setBuffer={setBuffer}
            error={false}
            helpertext="Select workspace for the resources (optional)"
            value={workspaceId}
            label="Workspace"
            onChange={(val: string | null) => setValue("workspaceId", val)}
          />
        </div>
      </PropertyCard>
      {constantBlocks.length > 0 && (
        <PropertyCard title="Constants">
          <div>
            <p className="m-0 mb-2 text-body2 text-fg-muted">
              Enter values for each constant. These values will be applied to
              all wired template inputs.
            </p>
            {constantBlocks.map((c) => {
              const raw = effectiveConstants[c.id];
              const isEmpty = String(raw).trim() === "";
              const isNumber = c.type === "number";
              return (
                <TextField
                  key={c.id}
                  label={c.name}
                  value={raw}
                  type={isNumber ? "number" : "text"}
                  onChange={(e) =>
                    setValue("constantValues", {
                      ...getValues("constantValues"),
                      [c.id]: e.target.value,
                    })
                  }
                  required
                  error={isEmpty}
                  helperText={isEmpty ? "This constant is required" : " "}
                  fullWidth
                  margin="normal"
                  startAdornment={
                    <Label
                      size="small"
                      tone="secondary"
                      icon={
                        isNumber ? <HeroHashtagIcon /> : <HeroLanguageIcon />
                      }
                      label={isNumber ? "Number" : "String"}
                      className="mr-2"
                    />
                  }
                />
              );
            })}
          </div>
        </PropertyCard>
      )}
      {allParentsResolved &&
        blueprint.templates?.map((t, idx) => {
          const scvs = scvsByTemplate[t.id] || [];
          const currentScv = selectedScv[t.id] || null;
          const vars = variableSchemas[t.id] || [];
          const wired = wiredVariables[t.id] || {};
          const missing = missingParents[t.id] || [];
          const vals = variableValues[t.id] || {};
          const missingVars = missingVariables[t.id] ?? new Set<string>();
          const visibleVars = vars.filter(
            (v) =>
              !v.restricted &&
              !v.sensitive &&
              // missing required values stay visible even with defaults hidden
              !(
                hideDefaults &&
                !missingVars.has(v.name) &&
                !wired[v.name] &&
                v.value !== null &&
                v.value !== undefined &&
                v.value !== ""
              ),
          );
          const totalNonRestricted = vars.filter(
            (v) => !v.restricted && !v.sensitive,
          ).length;
          const hiddenCount = totalNonRestricted - visibleVars.length;
          const isOptionDisabled = (option: IkEntity) =>
            option.status === "disabled";
          const missingCount =
            missingVars.size + (missingConfigs[t.id]?.size ?? 0);

          return (
            <PropertyCard
              key={t.id}
              title={
                <div className="flex items-center gap-2">
                  <StepNumber step={idx + 1} />
                  <span>{t.name}</span>
                  {Object.keys(wired).length > 0 && (
                    <Label
                      tone="info"
                      icon={<HeroLinkIcon />}
                      label={`${Object.keys(wired).length} wired`}
                    />
                  )}
                  {missingCount > 0 && (
                    <Label
                      tone="error"
                      icon={<HeroExclamationCircleIcon />}
                      label={`${missingCount} required missing`}
                    />
                  )}
                </div>
              }
            >
              {/* Source code version selector, abstract templates have none */}
              {!t.abstract && (
                <Autocomplete
                  options={scvs}
                  getOptionLabel={scvLabel}
                  renderOption={(opt: IkEntity) => (
                    <ReferenceContent
                      entityName="source_code_versions"
                      entity={opt}
                      fallback={scvLabel(opt)}
                    />
                  )}
                  renderValue={(opt: IkEntity) => (
                    <ReferenceContent
                      entityName="source_code_versions"
                      entity={opt}
                      fallback={scvLabel(opt)}
                    />
                  )}
                  value={scvs.find((s) => s.id === currentScv) || null}
                  onChange={(_e, newVal) =>
                    handleScvChange(t.id, newVal?.id || null)
                  }
                  disableClearable={false}
                  getOptionDisabled={isOptionDisabled}
                  isOptionEqualToValue={(opt, val) => opt.id === val.id}
                  fullWidth
                  label="Template Version"
                  margin="normal"
                  required
                  helperText={
                    scvs.length === 0
                      ? "No source code versions found for this template"
                      : "Select the template version to use"
                  }
                />
              )}
              <TextField
                label="Resource Name"
                value={resourceNames[t.id] ?? namingConventionOf(t)}
                onChange={(e) =>
                  setValue("resourceNames", {
                    ...getValues("resourceNames"),
                    [t.id]: e.target.value,
                  })
                }
                required
                error={!resourceNameOf(t, resourceNames)}
                helperText={
                  !resourceNameOf(t, resourceNames) && namingConventionOf(t)
                    ? `Enter a name, e.g. the naming convention ${namingConventionOf(t)}`
                    : "Variables in braces, e.g. {name}, are filled in when the resource is created. Copies of a template must end up with different names."
                }
                fullWidth
                margin="normal"
              />
              {/* Required dependency config */}
              {requiredConfigsOf(t).length > 0 && (
                <div className="mt-2 mb-2">
                  <h4 className="m-0 mb-2 text-body2 font-semibold">
                    Dependency Config
                  </h4>
                  {requiredConfigsOf(t).map((name) => {
                    // Rendered like the input variables: wired values show their source
                    const wiredCfg = wiredConfigs[t.id]?.[name];
                    const value = configValues[t.id]?.[name] ?? "";
                    const isMissing = missingConfigs[t.id]?.has(name) ?? false;
                    return (
                      <VariableCard
                        key={name}
                        name={name}
                        required
                        type="string"
                        description="Required configuration, inherited by child resources"
                      >
                        {wiredCfg ? (
                          <Tooltip
                            title={
                              wiredCfg.isConstantWire
                                ? `Value set by constant "${wiredCfg.sourceTemplateName}" in Constants`
                                : `This configuration will receive its value from "${wiredCfg.sourceTemplateName}"`
                            }
                            arrow
                          >
                            <Label
                              className="mt-2"
                              icon={
                                wiredCfg.isConstantWire ? (
                                  <HeroCodeBracketIcon />
                                ) : (
                                  <HeroLinkIcon />
                                )
                              }
                              label={
                                wiredCfg.isConstantWire
                                  ? `Constant: ${wiredCfg.sourceTemplateName}`
                                  : `Wired: ${wiredCfg.sourceTemplateName} -> ${wiredCfg.sourceOutput}`
                              }
                              size="small"
                              tone={
                                wiredCfg.isConstantWire ? "secondary" : "info"
                              }
                            />
                          </Tooltip>
                        ) : (
                          <TextField
                            value={value}
                            onChange={(e) =>
                              handleConfigChange(t.id, name, e.target.value)
                            }
                            required
                            error={isMissing}
                            helperText={isMissing ? "Required" : undefined}
                            size="small"
                            fullWidth
                          />
                        )}
                      </VariableCard>
                    );
                  })}
                </div>
              )}
              {/* Missing parent selectors */}
              {missing.length > 0 && (
                <Alert className="mb-2" severity="info">
                  This template requires parent resources (
                  {missing.map((p) => p.name).join(", ")}) - select them in
                  General Configuration above.
                </Alert>
              )}
              {/* Variables */}
              {totalNonRestricted > 0 ? (
                <Accordion standalone className="mt-4" defaultExpanded>
                  <AccordionSummary expandIcon={<HeroChevronDownIcon />}>
                    <div className="flex w-full items-center gap-2">
                      <div className="text-body2 font-semibold">
                        <div className="flex items-center gap-1.5">
                          Input Variables
                          <Label
                            size="small"
                            label={
                              hiddenCount > 0
                                ? `${visibleVars.length} of ${totalNonRestricted}`
                                : String(visibleVars.length)
                            }
                          />
                        </div>
                      </div>
                      <Tooltip
                        title={
                          hideDefaults
                            ? `Show ${hiddenCount} variables with defaults`
                            : "Hide variables with default values"
                        }
                        arrow
                      >
                        <span
                          className={cn(
                            hideDefaults
                              ? "text-primary"
                              : "text-action-active",
                            "ml-auto inline-flex cursor-pointer items-center justify-center rounded-surface p-1 hover:bg-hover",
                          )}
                          aria-label={
                            hideDefaults
                              ? `Show ${hiddenCount} variables with defaults`
                              : "Hide variables with default values"
                          }
                          onClick={(e) => {
                            e.stopPropagation();
                            setHideDefaults((prev) => !prev);
                          }}
                          onFocus={(e) => e.stopPropagation()}
                        >
                          {hideDefaults ? (
                            <HeroEyeIcon fontSize="small" />
                          ) : (
                            <HeroEyeSlashIcon fontSize="small" />
                          )}
                        </span>
                      </Tooltip>
                    </div>
                  </AccordionSummary>
                  <AccordionDetails>
                    <div>
                      {visibleVars.map((variable) => {
                        const isWired = !!wired[variable.name];
                        const wiredInfo = wired[variable.name];
                        const isConstantWired =
                          isWired && wiredInfo.isConstantWire;
                        const constantVal =
                          isConstantWired && wiredInfo.constantId
                            ? effectiveConstants[wiredInfo.constantId] || ""
                            : undefined;
                        const hasDefault =
                          !isWired &&
                          variable.value !== null &&
                          variable.value !== undefined &&
                          variable.value !== "";

                        return (
                          <ResourceVariableRow
                            key={variable.name}
                            variable={variable}
                            hasDefault={hasDefault}
                            field={{
                              value: isConstantWired
                                ? constantVal
                                : (vals[variable.name] ?? variable.value),
                              name: `${t.id}.${variable.name}`,
                              onChange: isConstantWired
                                ? () => {} // value set via constant input above
                                : (value: any) =>
                                    handleVariableChange(
                                      t.id,
                                      variable.name,
                                      value,
                                    ),
                            }}
                            isDisabled={isConstantWired}
                            fieldState={
                              missingVars.has(variable.name)
                                ? { error: { message: "Required" } }
                                : {}
                            }
                          >
                            {isWired ? (
                              <Tooltip
                                title={
                                  wiredInfo.isConstantWire
                                    ? `Value set by constant "${wiredInfo.sourceTemplateName}" in General Configuration`
                                    : `This variable will receive its value from the output of "${wiredInfo.sourceTemplateName}"`
                                }
                                arrow
                              >
                                <Label
                                  size="small"
                                  className="mt-2"
                                  icon={
                                    wiredInfo.isConstantWire ? (
                                      <HeroCodeBracketIcon />
                                    ) : (
                                      <HeroLinkIcon />
                                    )
                                  }
                                  label={
                                    wiredInfo.isConstantWire
                                      ? `Constant: ${wiredInfo.sourceTemplateName}`
                                      : `Wired: ${wiredInfo.sourceTemplateName} -> ${wiredInfo.sourceOutput}`
                                  }
                                  tone={
                                    wiredInfo.isConstantWire
                                      ? "secondary"
                                      : "info"
                                  }
                                />
                              </Tooltip>
                            ) : undefined}
                          </ResourceVariableRow>
                        );
                      })}
                    </div>
                  </AccordionDetails>
                </Accordion>
              ) : currentScv ? (
                <p className="m-0 mt-2 text-body2 text-fg-muted">
                  No input variables for this template version.
                </p>
              ) : null}
            </PropertyCard>
          );
        })}
    </PageContainer>
  );
};

BlueprintUsePage.path = "/blueprints/:blueprint_id/use";
