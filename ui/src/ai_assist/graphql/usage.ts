export const AI_ASSIST_USAGE_QUERY = `
  query AiAssistUsage($start: DateTime!, $end: DateTime!) {
    aiAssistUsage(start: $start, end: $end) {
      rows {
        userId
        userIdentifier
        integrationId
        integrationName
        provider
        model
        responses
        errors
        inputTokens
        outputTokens
        cacheReadTokens
        cacheWriteTokens
        toolCalls
        writeCalls
      }
      days { day responses inputTokens outputTokens }
    }
  }
`;
