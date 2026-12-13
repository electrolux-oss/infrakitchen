import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { StatusLabel } from "../../common/components/labels";
import { useConfig } from "../../common/context";
import { useEntityProvider } from "../../common/context/EntityContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { CODE_FONT_FAMILY } from "../../common/theme";
import { copyToClipboard } from "../../common/utils/clipboard";
import { HeroArrowPathIcon, HeroDocumentDuplicateIcon } from "../../icons";
import { ProviderIcon } from "../../icons/Icons";
import {
  getCommitTags,
  SourceCodeCommits,
} from "../../source_codes/components/SourceCodeCommits";
import { GqlSourceCodeCommit } from "../../source_codes/graphql";
import {
  Button,
  DataTableColumn,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  RenderCellParams,
  TextField,
  Tooltip,
} from "../../ui";
import {
  BUILD_SERVICE_MUTATION,
  GqlService,
  GqlServiceBuild,
  GqlServiceBuildImage,
  GqlServiceRegistry,
  GqlServiceSourceCode,
  SERVICE_BUILDS_QUERY,
  SERVICE_SOURCE_CODE_STATUS_QUERY,
  SYNC_SERVICE_SOURCE_CODE_MUTATION,
} from "../graphql";

import { IMAGE_TAG_RE, isActiveBuild, isActiveStatus } from "./builds";
import { PlatformSelector } from "./PlatformSelector";
import { ServiceCommitBuildsDialog } from "./ServiceCommitBuildsDialog";

const POLL_INTERVAL_MS = 5000;
const SYNC_POLL_INTERVAL_MS = 3000;
const SYNC_TIMEOUT_MS = 10 * 60 * 1000;
const FIRST_SYNC_TIMEOUT_MS = 60 * 1000;
const BUILDS_PER_PAGE = 500;
const MAX_VISIBLE_IMAGES = 2;

interface ImageChip {
  key: string;
  build: GqlServiceBuild;
  image: GqlServiceBuildImage | null;
}

interface ServiceCommitsProps {
  service: GqlService;
  sourceCode: GqlServiceSourceCode;
}

export const ServiceCommits = ({
  service,
  sourceCode,
}: ServiceCommitsProps) => {
  const { ikApi } = useConfig();
  const { actions, refreshEntity } = useEntityProvider();
  const [pageShas, setPageShas] = useState<string[]>([]);
  const [buildsBySha, setBuildsBySha] = useState<
    Record<string, GqlServiceBuild[]>
  >({});
  const [startingSha, setStartingSha] = useState<string | null>(null);
  const [expandedShas, setExpandedShas] = useState<Set<string>>(
    () => new Set(),
  );
  const [buildCommit, setBuildCommit] = useState<GqlSourceCodeCommit | null>(
    null,
  );
  const [buildsCommit, setBuildsCommit] = useState<GqlSourceCodeCommit | null>(
    null,
  );

  const registries = useMemo(
    () => service.registries ?? [],
    [service.registries],
  );
  const isConfigured = registries.length > 0;
  const usedTags = useMemo(
    () =>
      new Set(
        Object.values(buildsBySha)
          .flat()
          .filter((build) => build.status.toLowerCase() !== "error")
          .map((build) => build.tag),
      ),
    [buildsBySha],
  );
  const canBuild = actions.includes("build");
  const canSync = actions.includes("edit");

  const awaitingFirstSync =
    !isActiveStatus(sourceCode.status) &&
    !sourceCode.defaultBranch &&
    sourceCode.status.toLowerCase() !== "error";
  const [syncing, setSyncing] = useState(
    () => isActiveStatus(sourceCode.status) || awaitingFirstSync,
  );
  const syncTimeoutRef = useRef(
    awaitingFirstSync ? FIRST_SYNC_TIMEOUT_MS : SYNC_TIMEOUT_MS,
  );
  const syncStartedFromRef = useRef<string | null>(sourceCode.updatedAt);

  const startSync = useCallback(async () => {
    syncStartedFromRef.current = sourceCode.updatedAt;
    syncTimeoutRef.current = SYNC_TIMEOUT_MS;
    setSyncing(true);
    try {
      await ikApi.graphqlRequest(SYNC_SERVICE_SOURCE_CODE_MUTATION, {
        id: service.id,
      });
      notify("Commit sync started", "info");
    } catch (e) {
      setSyncing(false);
      notifyError(e);
    }
  }, [ikApi, service.id, sourceCode.updatedAt]);

  useEffect(() => {
    if (!syncing) return;
    const deadline = Date.now() + syncTimeoutRef.current;
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const poll = async () => {
      try {
        const response = await ikApi.graphqlRequest<{
          service: {
            sourceCode: { status: string; updatedAt: string } | null;
          } | null;
        }>(SERVICE_SOURCE_CODE_STATUS_QUERY, { id: service.id });
        const current = response.service?.sourceCode;
        const finished =
          !!current &&
          !isActiveStatus(current.status) &&
          current.updatedAt !== syncStartedFromRef.current;
        if (cancelled) return;
        if (!finished && Date.now() < deadline) {
          timer = setTimeout(poll, SYNC_POLL_INTERVAL_MS);
          return;
        }

        setSyncing(false);
        if (current?.status.toLowerCase() === "error") {
          notifyError(new Error("Syncing the repository failed, see its logs"));
        }
        refreshEntity?.();
      } catch (e) {
        if (cancelled) return;
        setSyncing(false);
        notifyError(e);
      }
    };
    timer = setTimeout(poll, SYNC_POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [syncing, ikApi, service.id, refreshEntity]);

  const loadBuilds = useCallback(
    async (shas: string[]) => {
      if (shas.length === 0) {
        setBuildsBySha({});
        return;
      }
      try {
        const response = await ikApi.graphqlRequest<{
          serviceBuilds: GqlServiceBuild[];
        }>(SERVICE_BUILDS_QUERY, {
          serviceId: service.id,
          commitShas: shas,
          range: [0, BUILDS_PER_PAGE],
        });
        const bySha: Record<string, GqlServiceBuild[]> = {};
        for (const build of response.serviceBuilds || []) {
          (bySha[build.commitSha] ??= []).push(build);
        }
        setBuildsBySha(bySha);
      } catch (e) {
        notifyError(e);
      }
    },
    [ikApi, service.id],
  );

  const handlePageLoaded = useCallback((commits: GqlSourceCodeCommit[]) => {
    setPageShas(commits.map((commit) => commit.sha));
  }, []);

  useEffect(() => {
    void loadBuilds(pageShas);
  }, [loadBuilds, pageShas]);

  const hasActiveBuild = useMemo(
    () =>
      Object.values(buildsBySha).some((builds) => builds.some(isActiveBuild)),
    [buildsBySha],
  );

  useEffect(() => {
    if (!hasActiveBuild) return;
    const timer = setInterval(
      () => void loadBuilds(pageShas),
      POLL_INTERVAL_MS,
    );
    return () => clearInterval(timer);
  }, [hasActiveBuild, loadBuilds, pageShas]);

  const startBuild = useCallback(
    async (commit: GqlSourceCodeCommit, tag: string, platforms: string[]) => {
      setStartingSha(commit.sha);
      try {
        await ikApi.graphqlRequest(BUILD_SERVICE_MUTATION, {
          serviceId: service.id,
          commitSha: commit.sha,
          tag,
          platforms,
        });
        notify(`Build of ${commit.shortSha} as ${tag} queued`, "success");
        setBuildCommit(null);
        await loadBuilds(pageShas);
      } catch (e) {
        notifyError(e);
      } finally {
        setStartingSha(null);
      }
    },
    [ikApi, service.id, loadBuilds, pageShas],
  );

  const imageColumns: DataTableColumn<GqlSourceCodeCommit>[] = useMemo(
    () => [
      {
        field: "images",
        headerName: "Images",
        flex: 0.8,
        minWidth: 160,
        sortable: false,
        renderCell: (params: RenderCellParams<GqlSourceCodeCommit>) => {
          const commit = params.row;
          const builds = buildsBySha[commit.sha];
          if (!builds?.length) return null;
          const chips = builds.flatMap<ImageChip>((build) =>
            build.images.length > 0
              ? build.images.map((image) => ({
                  key: `${build.id}/${image.registryIntegrationId}/${image.imageRepository}`,
                  build,
                  image,
                }))
              : [{ key: build.id, build, image: null }],
          );
          const expanded = expandedShas.has(commit.sha);
          const visible = expanded ? chips : chips.slice(0, MAX_VISIBLE_IMAGES);
          const hidden = chips.length - visible.length;
          return (
            <div className="flex min-w-0 flex-wrap gap-1 py-1">
              {visible.map(({ key, build, image }) => (
                <Tooltip
                  key={key}
                  title={
                    <span
                      className="break-all"
                      style={{ fontFamily: CODE_FONT_FAMILY }}
                    >
                      {image
                        ? (image.image ??
                          `${image.imageRepository}:${build.tag}`)
                        : build.tag}
                    </span>
                  }
                >
                  <span className="flex max-w-full min-w-0 items-center overflow-hidden rounded-surface border border-solid border-divider">
                    <button
                      type="button"
                      className="flex min-w-0 cursor-pointer items-center gap-1.5 border-0 bg-transparent px-1.5 py-0.5 text-left text-inherit hover:bg-hover"
                      aria-label={`Show image ${build.tag} built from ${commit.shortSha}`}
                      onClick={() => setBuildsCommit(commit)}
                    >
                      <StatusLabel status={build.status} compact />
                      {image ? (
                        <span className="inline-flex min-w-0 items-center gap-1">
                          <ProviderIcon
                            provider={image.registryProvider}
                            size={14}
                          />
                          <span className="truncate text-body2">
                            {image.registryName}
                          </span>
                        </span>
                      ) : (
                        <span
                          className="truncate text-body2"
                          style={{ fontFamily: CODE_FONT_FAMILY }}
                        >
                          {build.tag}
                        </span>
                      )}
                    </button>
                    {image?.image && (
                      <button
                        type="button"
                        className="flex shrink-0 cursor-pointer items-center self-stretch border-0 border-l border-solid border-divider bg-transparent px-1 text-fg-muted hover:bg-hover hover:text-inherit"
                        aria-label={`Copy ${image.image}`}
                        onClick={() => {
                          const reference = image.image as string;
                          copyToClipboard(reference).then(
                            () => notify("Copied to clipboard", "info"),
                            notifyError,
                          );
                        }}
                      >
                        <HeroDocumentDuplicateIcon className="text-[14px]" />
                      </button>
                    )}
                  </span>
                </Tooltip>
              ))}
              {hidden > 0 && (
                <button
                  type="button"
                  className="flex shrink-0 cursor-pointer items-center rounded-surface border border-solid border-divider bg-transparent px-1.5 py-0.5 text-body2 text-fg-muted hover:bg-hover"
                  aria-label={`Show all ${chips.length} images built from ${commit.shortSha}`}
                  onClick={() =>
                    setExpandedShas((prev) => new Set(prev).add(commit.sha))
                  }
                >
                  +{hidden}
                </button>
              )}
            </div>
          );
        },
      },
    ],
    [buildsBySha, expandedShas],
  );

  const renderActions = useCallback(
    (commit: GqlSourceCodeCommit) => {
      const builds = buildsBySha[commit.sha] ?? [];
      const built = builds.length > 0;
      const active = builds.some(isActiveBuild);
      const reason = active ? "Already building" : null;
      return (
        <Tooltip title={reason}>
          <span>
            <Button
              variant="text"
              loading={startingSha === commit.sha}
              disabled={!!reason}
              onClick={() => setBuildCommit(commit)}
              aria-label={`Build image at ${commit.shortSha}`}
            >
              {built ? "Rebuild" : "Build"}
            </Button>
          </span>
        </Tooltip>
      );
    },
    [buildsBySha, startingSha],
  );

  return (
    <>
      {canSync && (
        <div className="mb-2 flex justify-end">
          <Button
            variant="outlined"
            startIcon={<HeroArrowPathIcon fontSize="small" />}
            loading={syncing}
            disabled={syncing}
            onClick={() => void startSync()}
          >
            {syncing ? "Syncing…" : "Sync commits"}
          </Button>
        </div>
      )}
      <SourceCodeCommits
        sourceCodeId={sourceCode.id}
        branch={sourceCode.defaultBranch}
        total={sourceCode.commitCount}
        tags={getCommitTags(sourceCode.gitTags, sourceCode.gitTagShas)}
        lastSyncedAt={sourceCode.updatedAt}
        extraColumns={imageColumns}
        renderActions={isConfigured && canBuild ? renderActions : undefined}
        actionsWidth={100}
        onPageLoaded={handlePageLoaded}
        syncing={syncing}
      />
      {buildsCommit && (
        <ServiceCommitBuildsDialog
          commit={buildsCommit}
          builds={buildsBySha[buildsCommit.sha] ?? []}
          onClose={() => setBuildsCommit(null)}
        />
      )}
      {buildCommit && (
        <BuildTagDialog
          commit={buildCommit}
          registries={registries}
          defaultPlatforms={service.buildPlatforms}
          usedTags={usedTags}
          loading={startingSha === buildCommit.sha}
          onClose={() => setBuildCommit(null)}
          onBuild={(tag, platforms) =>
            void startBuild(buildCommit, tag, platforms)
          }
        />
      )}
    </>
  );
};

interface BuildTagDialogProps {
  commit: GqlSourceCodeCommit;
  registries: GqlServiceRegistry[];
  defaultPlatforms: string[];
  usedTags: Set<string>;
  loading: boolean;
  onClose: () => void;
  onBuild: (tag: string, platforms: string[]) => void;
}

const BuildTagDialog = ({
  commit,
  registries,
  defaultPlatforms,
  usedTags,
  loading,
  onClose,
  onBuild,
}: BuildTagDialogProps) => {
  const withSuffix = (prefix: string) =>
    prefix ? `${prefix}-${commit.shortSha}` : commit.shortSha;
  const [suggestedPrefix] = useState(() => {
    let candidate = "";
    for (let n = 2; usedTags.has(withSuffix(candidate)); n++) {
      candidate = String(n);
    }
    return candidate;
  });
  const [prefix, setPrefix] = useState(suggestedPrefix);
  const [platforms, setPlatforms] = useState(defaultPlatforms);
  const trimmedPrefix = prefix.trim();
  const fullTag = withSuffix(trimmedPrefix);
  const used = usedTags.has(fullTag);
  const validTag = IMAGE_TAG_RE.test(fullTag);
  const invalid = !validTag || used || platforms.length === 0;
  const pushedTag = [commit.shortSha, commit.sha].find((t) => usedTags.has(t));
  const rebuild = !!pushedTag && trimmedPrefix === suggestedPrefix;

  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Build {commit.shortSha}</DialogTitle>
      <DialogContent>
        <TextField
          label="Image tag"
          value={prefix}
          placeholder="Optional prefix, e.g. v1.2.0"
          onChange={(e) => setPrefix(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !invalid && !loading)
              onBuild(fullTag, platforms);
          }}
          endAdornment={
            <span
              className="shrink-0 text-fg-muted"
              style={{ fontFamily: CODE_FONT_FAMILY }}
            >
              {trimmedPrefix ? `-${commit.shortSha}` : commit.shortSha}
            </span>
          }
          error={used || !validTag}
          helperText={
            used
              ? `Tag ${fullTag} is already used by a build of this service`
              : !validTag
                ? "Letters, digits, '_', '.' and '-', not starting with '.' or '-', at most 128 characters"
                : rebuild
                  ? `${pushedTag} is already pushed and a tag can only be pushed once, so a rebuild needs a prefix`
                  : "The tag always ends with the commit hash. A tag can only be pushed once; Build checks the registries for it first"
          }
          fullWidth
          margin="normal"
          autoFocus
        />
        <div className="mt-2 text-body2 font-medium text-fg-muted">
          Platforms
        </div>
        <PlatformSelector value={platforms} onChange={setPlatforms} />
        <div className="mt-2 text-body2 font-medium text-fg-muted">
          Pushed as
        </div>
        <ul className="m-0 mt-1 flex list-none flex-col gap-1.5 p-0">
          {registries.map((registry) => (
            <li key={registry.id} className="flex min-w-0 flex-col gap-0.5">
              {registry.registryIntegration && (
                <span className="text-body2">
                  {registry.registryIntegration.name}
                </span>
              )}
              <span
                className="text-body2 break-all text-fg-muted"
                style={{ fontFamily: CODE_FONT_FAMILY }}
              >
                {registry.imageRepository}:{fullTag}
              </span>
            </li>
          ))}
        </ul>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="contained"
          loading={loading}
          disabled={invalid}
          onClick={() => onBuild(fullTag, platforms)}
        >
          Build
        </Button>
      </DialogActions>
    </Dialog>
  );
};
