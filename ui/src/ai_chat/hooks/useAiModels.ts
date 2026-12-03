import { useEffect, useState } from "react";

import { useConfig } from "../../common/context/ConfigContext";
import { AI_MODELS_QUERY } from "../graphql";
import { AiModelOption } from "../types";

// listing asks the provider, so each integration is asked once per page load
const cache = new Map<string, Promise<AiModelOption[]>>();

/** Models the AI integration can use. Empty while loading or when listing fails. */
export const useAiModels = (integrationId: string) => {
  const { ikApi } = useConfig();
  const [models, setModels] = useState<AiModelOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setModels([]);
    setError(null);
    if (!integrationId) return;
    let cancelled = false;
    let request = cache.get(integrationId);
    if (!request) {
      request = ikApi
        .graphqlRequest<{ aiModels: AiModelOption[] }>(AI_MODELS_QUERY, {
          integrationId,
        })
        .then((response) => response.aiModels);
      cache.set(integrationId, request);
      // a failed listing is asked again next time
      request.catch(() => cache.delete(integrationId));
    }
    setLoading(true);
    request
      .then((result) => {
        if (!cancelled) setModels(result);
      })
      .catch((reason: unknown) => {
        if (!cancelled)
          setError(reason instanceof Error ? reason.message : String(reason));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ikApi, integrationId]);

  return { models, loading, error };
};
