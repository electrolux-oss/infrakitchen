/** Filter for user pickers: deactivated users can't be selected for new assignments. */
export const ACTIVE_USERS_FILTER = { deactivated: false };

export const USERS_SHORT_QUERY = `
  query UsersShort($filter: JSON, $sort: [String!], $range: [Int!]) {
    users(filter: $filter, sort: $sort, range: $range) {
      id
      identifier
      provider
      displayName
      entityName
    }
  }
`;

export interface UserDeletionImpactItem {
  table: string;
  count: number;
}

export interface UserDeletionImpact {
  deleted: UserDeletionImpactItem[];
  cleared: UserDeletionImpactItem[];
  blocking: UserDeletionImpactItem[];
}

export const USER_DELETION_IMPACT_QUERY = `
  query UserDeletionImpact($id: UUID!) {
    userDeletionImpact(id: $id) {
      deleted { table count }
      cleared { table count }
      blocking { table count }
    }
  }
`;
