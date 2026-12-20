import { useEffect, useState } from "react";

import { useConfig } from "../../common/context/ConfigContext";
import { notifyError } from "../../common/hooks/useNotification";
import { GqlIntegrationShort } from "../../integrations/graphql";
import { AI_INTEGRATIONS_QUERY } from "../graphql";

/** Enabled AI integrations the signed-in user can read, so can chat with. */
export const useAiIntegrations = () => {
  const { ikApi } = useConfig();
  const [integrations, setIntegrations] = useState<GqlIntegrationShort[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    ikApi
      .graphqlRequest<{ integrations: GqlIntegrationShort[] }>(
        AI_INTEGRATIONS_QUERY,
        { filter: { integration_type: "ai", status: "enabled" } },
      )
      .then((response) => {
        if (!cancelled) setIntegrations(response.integrations);
      })
      .catch((error) => {
        if (!cancelled) notifyError(error);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ikApi]);

  return { integrations, loading };
};
