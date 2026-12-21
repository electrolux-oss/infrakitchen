import { useCallback, useEffect, useState } from "react";

import { useConfig } from "../../common";
import { notifyError } from "../../common/hooks/useNotification";
import { COST_ANNOTATIONS_QUERY } from "../graphql";
import { CostAnnotation } from "../types";

/** Annotations newest first, within the range when one is given. */
export function useCostAnnotations(dateFrom?: string, dateTo?: string) {
  const { ikApi } = useConfig();
  const [annotations, setAnnotations] = useState<CostAnnotation[]>([]);

  const reload = useCallback(async () => {
    try {
      const response = await ikApi.graphqlRequest<{
        costAnnotations: CostAnnotation[];
      }>(COST_ANNOTATIONS_QUERY, { dateFrom, dateTo });
      setAnnotations(response.costAnnotations);
    } catch (error) {
      notifyError(error);
    }
  }, [ikApi, dateFrom, dateTo]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { annotations, reload };
}
