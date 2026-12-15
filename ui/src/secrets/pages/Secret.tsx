import { useCallback, useState } from "react";

import { EntityPermissionWrapper, useConfig } from "../../common";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroCheckBadgeIcon, HeroKeyIcon } from "../../icons";
import { Button } from "../../ui";
import { SecretContent } from "../components/SecretContent";
import { SECRET_DETAIL_FIELDS, VALIDATE_SECRET_MUTATION } from "../graphql";
import { SecretValidationResult } from "../types";

export const SecretPage = () => {
  const secret_id = useEntityPageId("secret_id");

  const { ikApi } = useConfig();
  const [loading, setLoading] = useState(false);

  const handleValidation = useCallback(async () => {
    if (!secret_id) {
      notifyError(new Error("Secret ID is missing."));
      return;
    }

    setLoading(true);
    try {
      const response = await ikApi.graphqlRequest<{
        validateSecret: SecretValidationResult;
      }>(VALIDATE_SECRET_MUTATION, { id: secret_id });

      const result = response.validateSecret;
      if (result.isValid) {
        notify(result.message, "success");
      } else {
        notifyError(
          new Error(
            `Validation failed: ${result.message || "No message provided."}`,
          ),
        );
      }
    } catch (error: any) {
      notifyError(error);
    } finally {
      setLoading(false);
    }
  }, [ikApi, secret_id]);

  return (
    <EntityProvider
      entity_name="secret"
      entity_id={secret_id || ""}
      entityFields={SECRET_DETAIL_FIELDS}
    >
      <EntityContainer
        titleIcon={<HeroKeyIcon />}
        actions={
          <>
            <EntityPermissionWrapper
              requiredPermission="api:secret"
              permissionAction="write"
            >
              <Button
                startIcon={<HeroCheckBadgeIcon />}
                variant="outlined"
                onClick={handleValidation}
                loading={loading}
              >
                Validate
              </Button>
            </EntityPermissionWrapper>
            <EntityRefreshButton />
          </>
        }
      >
        <SecretContent />
      </EntityContainer>
    </EntityProvider>
  );
};

SecretPage.path = "/secrets/:secret_id/:tab?";
