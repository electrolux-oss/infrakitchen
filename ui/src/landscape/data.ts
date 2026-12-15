import { type LayoutRequest, runSimulation } from "./layoutSimulation";
import {
  GqlLandscapeResource,
  GqlLandscapeRepository,
  GqlLandscapeIntegration,
  GqlLandscapeTemplateSource,
  GqlLandscapeService,
  SimNode,
  Link,
  Layout,
  LandscapeData,
} from "./types";

export const PAGE_SIZE = 1000;
export const RESOURCES_QUERY = `
  query ResourceLandscape($range: [Int!], $filter: JSON) {
    resources(range: $range, filter: $filter) {
      id
      name
      state
      template { id name }
      integrationIds { id }
      parents { id }
      project { id name }
      sourceCodeVersion {
        id
        lifecycleState
        sourceCode { id identifier sourceCodeProvider }
      }
    }
  }
`;

export const SERVICES_QUERY = `
  query ServiceLandscape($range: [Int!], $filter: JSON) {
    services(range: $range, filter: $filter) {
      id
      name
      project { id name }
      sourceCode { id identifier sourceCodeProvider }
    }
  }
`;

export const SOURCE_CODES_QUERY = `
  query SourceCodeLandscape($range: [Int!]) {
    sourceCodes(range: $range) {
      id
      identifier
      sourceCodeProvider
      integration { id }
    }
  }
`;

export const TEMPLATE_SOURCES_QUERY = `
  query TemplateSourceLandscape($range: [Int!]) {
    sourceCodeVersions(range: $range) {
      id
      template { id name }
      sourceCode { id identifier sourceCodeProvider }
    }
  }
`;

export const INTEGRATIONS_QUERY = `
  query IntegrationLandscape($range: [Int!]) {
    integrations(range: $range) {
      id
      name
      integrationProvider
    }
  }
`;

export const PROJECT_LIST_QUERY = `
  query ProjectLandscapeList($range: [Int!]) {
    projects(range: $range, sort: ["name", "ASC"]) {
      id
      name
      description
      status
      resourcesCount
      servicesCount
    }
  }
`;

export const RESOURCE_TEMPLATES_QUERY = `
  query ResourceTemplatesByProject($range: [Int!], $filter: JSON) {
    resources(range: $range, filter: $filter) {
      template { id name }
      project { id }
    }
  }
`;

export type Request = <T>(
  query: string,
  variables: Record<string, unknown>,
) => Promise<T>;

export async function fetchAll<T>(
  request: Request,
  query: string,
  field: string,
  filter?: Record<string, unknown>,
): Promise<T[]> {
  const all: T[] = [];
  for (let skip = 0; ; skip += PAGE_SIZE) {
    const page = (
      await request<Record<string, T[]>>(query, {
        range: [skip, skip + PAGE_SIZE],
        filter,
      })
    )[field];
    all.push(...page);
    if (page.length < PAGE_SIZE) return all;
  }
}

export interface ProjectEntities {
  resources: GqlLandscapeResource[];
  services: GqlLandscapeService[];
}

export interface SharedEntities {
  repositories: GqlLandscapeRepository[];
  templateSources: GqlLandscapeTemplateSource[];
  integrations: GqlLandscapeIntegration[];
}

export async function fetchProjectEntities(
  request: Request,
  projectId: string,
): Promise<ProjectEntities> {
  const filter = { project_id: [projectId] };
  const [resources, services] = await Promise.all([
    fetchAll<GqlLandscapeResource>(
      request,
      RESOURCES_QUERY,
      "resources",
      filter,
    ),
    // Services are optional, and may be disabled or not permitted
    fetchAll<GqlLandscapeService>(
      request,
      SERVICES_QUERY,
      "services",
      filter,
    ).catch(() => []),
  ]);
  return { resources, services };
}

export async function fetchSharedEntities(
  request: Request,
): Promise<SharedEntities> {
  const [repositories, templateSources, integrations] = await Promise.all([
    fetchAll<GqlLandscapeRepository>(
      request,
      SOURCE_CODES_QUERY,
      "sourceCodes",
    ).catch(() => []),
    fetchAll<GqlLandscapeTemplateSource>(
      request,
      TEMPLATE_SOURCES_QUERY,
      "sourceCodeVersions",
    ).catch(() => []),
    fetchAll<GqlLandscapeIntegration>(
      request,
      INTEGRATIONS_QUERY,
      "integrations",
    ).catch(() => []),
  ]);
  return { repositories, templateSources, integrations };
}

export function assembleLandscape(
  { resources, services }: ProjectEntities,
  {
    repositories: allRepositories,
    templateSources,
    integrations: allIntegrations,
  }: SharedEntities,
): LandscapeData {
  // Only what the project's entities touch is shown, not the whole instance
  const templateIds = new Set(
    resources.flatMap((r) => (r.template ? [r.template.id] : [])),
  );
  const repositoryIds = new Set(
    [...resources, ...services].flatMap((e) => {
      const repo =
        "sourceCode" in e ? e.sourceCode : e.sourceCodeVersion?.sourceCode;
      return repo ? [repo.id] : [];
    }),
  );
  const projectTemplateSources = templateSources.filter(
    (v) => v.template && templateIds.has(v.template.id),
  );
  for (const v of projectTemplateSources) {
    if (v.sourceCode) repositoryIds.add(v.sourceCode.id);
  }
  const repositories = allRepositories.filter((c) => repositoryIds.has(c.id));
  const integrationIds = new Set(
    resources.flatMap((r) => (r.integrationIds ?? []).map((i) => i.id)),
  );
  for (const c of repositories) {
    if (c.integration) integrationIds.add(c.integration.id);
  }
  return {
    resources,
    projects: [],
    services,
    repositories,
    templates: [],
    templateSources: projectTemplateSources,
    integrations: allIntegrations.filter((i) => integrationIds.has(i.id)),
  };
}

/**
 * Runs the force simulation in a worker so a big graph doesn't freeze the
 * page while it settles. Falls back to the page itself where workers fail.
 */
export function simulateLayout(
  request: LayoutRequest,
  signal: AbortSignal,
): Promise<Float64Array> {
  return new Promise((resolve, reject) => {
    let worker: Worker;
    try {
      worker = new Worker(new URL("./layoutWorker.ts", import.meta.url), {
        type: "module",
      });
    } catch {
      resolve(runSimulation(request));
      return;
    }
    const done = () => {
      worker.terminate();
      signal.removeEventListener("abort", onAbort);
    };
    const onAbort = () => {
      done();
      reject(new DOMException("Layout cancelled", "AbortError"));
    };
    signal.addEventListener("abort", onAbort);
    worker.onmessage = (e: MessageEvent<Float64Array>) => {
      done();
      resolve(e.data);
    };
    worker.onerror = () => {
      done();
      resolve(runSimulation(request));
    };
    worker.postMessage(request);
  });
}

/** Force-directed layout, run to rest up front so the graph opens settled. */
export async function computeLayout(
  {
    resources,
    projects,
    services,
    repositories,
    templates,
    templateSources,
    integrations,
  }: LandscapeData,
  signal: AbortSignal,
): Promise<Layout> {
  const byId = new Map(resources.map((r) => [r.id, r]));
  const projectsById = new Map(projects.map((p) => [p.id, p]));
  const repositoriesById = new Map(repositories.map((c) => [c.id, c]));
  const repositoryOf = (e: GqlLandscapeResource | GqlLandscapeService) =>
    "sourceCode" in e ? e.sourceCode : e.sourceCodeVersion?.sourceCode;
  for (const e of [...resources, ...services]) {
    const repo = repositoryOf(e);
    // The nested copy has no integration, so keep the full one when present
    if (repo && !repositoriesById.has(repo.id)) {
      repositoriesById.set(repo.id, repo);
    }
  }
  const templatesById = new Map(templates.map((t) => [t.id, t]));
  for (const r of resources) {
    if (r.template) templatesById.set(r.template.id, r.template);
  }
  for (const v of templateSources) {
    if (v.template) templatesById.set(v.template.id, v.template);
    if (v.sourceCode && !repositoriesById.has(v.sourceCode.id)) {
      repositoriesById.set(v.sourceCode.id, v.sourceCode);
    }
  }
  const integrationsById = new Map(integrations.map((i) => [i.id, i]));
  const servicesById = new Map(services.map((svc) => [svc.id, svc]));
  for (const e of [...resources, ...services]) {
    if (e.project) projectsById.set(e.project.id, e.project);
  }
  const links: Link[] = [];
  const degree = new Map<string, number>();
  for (const r of resources) {
    for (const p of r.parents ?? []) {
      if (!byId.has(p.id)) continue;
      links.push({ source: p.id, target: r.id });
      degree.set(p.id, (degree.get(p.id) ?? 0) + 1);
      degree.set(r.id, (degree.get(r.id) ?? 0) + 1);
    }
  }

  for (const r of resources) {
    if (!r.project) continue;
    links.push({ source: r.project.id, target: r.id });
    degree.set(r.project.id, (degree.get(r.project.id) ?? 0) + 1);
  }

  for (const svc of services) {
    if (!svc.project) continue;
    links.push({ source: svc.project.id, target: svc.id });
    degree.set(svc.project.id, (degree.get(svc.project.id) ?? 0) + 1);
    degree.set(svc.id, (degree.get(svc.id) ?? 0) + 1);
  }

  for (const e of [...resources, ...services]) {
    const repo = repositoryOf(e);
    if (!repo) continue;
    links.push({ source: repo.id, target: e.id });
    degree.set(repo.id, (degree.get(repo.id) ?? 0) + 1);
  }

  for (const r of resources) {
    if (!r.template) continue;
    links.push({ source: r.template.id, target: r.id });
    degree.set(r.template.id, (degree.get(r.template.id) ?? 0) + 1);
    degree.set(r.id, (degree.get(r.id) ?? 0) + 1);
  }

  for (const r of resources) {
    for (const i of r.integrationIds ?? []) {
      if (!integrationsById.has(i.id)) continue;
      links.push({ source: i.id, target: r.id });
      degree.set(i.id, (degree.get(i.id) ?? 0) + 1);
      degree.set(r.id, (degree.get(r.id) ?? 0) + 1);
    }
  }
  for (const repo of repositoriesById.values()) {
    const id = repo.integration?.id;
    if (!id || !integrationsById.has(id)) continue;
    links.push({ source: id, target: repo.id });
    degree.set(id, (degree.get(id) ?? 0) + 1);
    degree.set(repo.id, (degree.get(repo.id) ?? 0) + 1);
  }

  // Many versions can tie the same template to the same repository
  const templateRepoLinks = new Set<string>();
  for (const v of templateSources) {
    if (!v.template || !v.sourceCode) continue;
    const key = `${v.sourceCode.id}:${v.template.id}`;
    if (templateRepoLinks.has(key)) continue;
    templateRepoLinks.add(key);
    links.push({ source: v.sourceCode.id, target: v.template.id });
    degree.set(v.sourceCode.id, (degree.get(v.sourceCode.id) ?? 0) + 1);
    degree.set(v.template.id, (degree.get(v.template.id) ?? 0) + 1);
  }

  // Every kind is sized by how connected it is, so hubs stand out
  const radiusOf = (links: number) => Math.min(40, 4 + Math.sqrt(links) * 3);

  const nodes: SimNode[] = [
    ...[...integrationsById.keys()].map((id) => ({
      id,
      kind: "integration" as const,
      radius: radiusOf(degree.get(id) ?? 0),
    })),
    ...[...templatesById.keys()].map((id) => ({
      id,
      kind: "template" as const,
      radius: radiusOf(degree.get(id) ?? 0),
    })),
    ...[...projectsById.keys()].map((id) => ({
      id,
      kind: "project" as const,
      radius: radiusOf(degree.get(id) ?? 0),
      group: id,
    })),
    ...[...repositoriesById.keys()].map((id) => ({
      id,
      kind: "repository" as const,
      radius: radiusOf(degree.get(id) ?? 0),
    })),
    ...services.map((svc) => ({
      id: svc.id,
      kind: "service" as const,
      radius: radiusOf(degree.get(svc.id) ?? 0),
      group: svc.project?.id,
    })),
    ...resources.map((r) => ({
      id: r.id,
      kind: "resource" as const,
      radius: radiusOf(degree.get(r.id) ?? 0),
      group: r.project?.id,
    })),
  ];
  const ticks =
    nodes.length > 1500
      ? 120
      : Math.min(400, 120 + Math.ceil(nodes.length / 4));
  const positions = await simulateLayout(
    {
      nodes: nodes.map(({ id, radius, group, kind }) => ({
        id,
        radius,
        group,
        ring:
          kind === "integration" ||
          kind === "template" ||
          kind === "repository",
      })),
      links,
      ticks,
    },
    signal,
  );
  nodes.forEach((n, i) => {
    n.x = positions[i * 2];
    n.y = positions[i * 2 + 1];
  });

  return {
    nodes: nodes as Layout["nodes"],
    links,
    resources: byId,
    projects: projectsById,
    services: servicesById,
    repositories: repositoriesById,
    templates: templatesById,
    integrations: integrationsById,
  };
}
