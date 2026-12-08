import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { useConfig } from "../../common/context/ConfigContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { HeroPlayCircleIcon } from "../../icons";
import { Button } from "../../ui";
import { BlueprintContent } from "../components/BlueprintContent";
import { BLUEPRINT_FIELDS } from "../graphql";

export const BlueprintPage = () => {
  const blueprint_id = useEntityPageId("blueprint_id");
  const navigate = useNavigate();
  const { linkPrefix } = useConfig();

  return (
    <EntityProvider
      entity_name="blueprint"
      entity_id={blueprint_id || ""}
      entityFields={BLUEPRINT_FIELDS}
    >
      <EntityContainer
        titleIcon={entityIcons.blueprint}
        actions={
          <>
            <PermissionWrapper
              requiredPermission="api:blueprint"
              permissionAction="read"
            >
              <Button
                size="small"
                startIcon={<HeroPlayCircleIcon />}
                onClick={() =>
                  navigate(`${linkPrefix}blueprints/${blueprint_id}/use`)
                }
              >
                Use Blueprint
              </Button>
            </PermissionWrapper>
            <EntityRefreshButton />
          </>
        }
      >
        <BlueprintContent />
      </EntityContainer>
    </EntityProvider>
  );
};

BlueprintPage.path = "/blueprints/:blueprint_id/:tab?";
