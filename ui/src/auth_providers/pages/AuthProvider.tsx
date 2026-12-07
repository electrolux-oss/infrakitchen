import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { HeroFingerPrintIcon } from "../../icons";
import { AuthProviderContent } from "../components/AuthProviderContent";
import { AUTH_PROVIDER_FIELDS } from "../graphql";

export const AuthProviderPage = () => {
  const auth_provider_id = useEntityPageId("auth_provider_id");

  return (
    <EntityProvider
      entity_name="authProvider"
      entity_id={auth_provider_id || ""}
      entityFields={AUTH_PROVIDER_FIELDS}
    >
      <EntityContainer titleIcon={<HeroFingerPrintIcon />}>
        <AuthProviderContent />
      </EntityContainer>
    </EntityProvider>
  );
};

AuthProviderPage.path = "/auth_providers/:auth_provider_id/:tab?";
