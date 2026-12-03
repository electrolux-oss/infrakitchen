import { useEffect, useState } from "react";

import { useConfig } from "../../common/context/ConfigContext";
import { notifyError } from "../../common/hooks/useNotification";
import { AI_INTEGRATIONS_QUERY } from "../graphql";
import { AiIntegrationOption } from "../types";

/** Enabled AI integrations the signed-in user can read, so can chat with. */
export const useAiIntegrations = () => {
  const { ikApi } = useConfig();
  const [integrations, setIntegrations] = useState<AiIntegrationOption[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    ikApi
      .graphqlRequest<{ integrations: AiIntegrationOption[] }>(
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
