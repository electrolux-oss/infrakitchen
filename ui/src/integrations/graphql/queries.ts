export const INTEGRATION_OIDC_QUERY = `
  query IntegrationOidc($id: UUID!) {
    integrationOidc(id: $id) {
      issuerUrl
      jwksUrl
      audience
      jwksFilename
      jwksContentBase64
    }
  }
`;

export const LINKED_INTEGRATION_QUERY = `
  query LinkedIntegration($id: UUID!) {
    integration(id: $id) {
      id
      name
      integrationProvider
    }
  }
`;
