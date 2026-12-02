import { SERVICE_BUILD_FIELDS } from "./fragments";

// Needs only the service read permission
export const SERVICE_SOURCE_CODE_STATUS_QUERY = `
  query ServiceSourceCodeStatus($id: UUID!) {
    service(id: $id) {
      id
      sourceCode {
        id
        status
        updatedAt
      }
    }
  }
`;

export const SERVICE_BUILDS_QUERY = `
  query ServiceBuilds($serviceId: UUID!, $commitShas: [String!], $range: [Int!]) {
    serviceBuilds(serviceId: $serviceId, commitShas: $commitShas, range: $range) {
      ${SERVICE_BUILD_FIELDS}
    }
    serviceBuildsCount(serviceId: $serviceId)
  }
`;
