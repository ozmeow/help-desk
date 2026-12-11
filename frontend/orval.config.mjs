import { defineConfig } from 'orval'

const input = '../contracts/openapi.json'
const generated = './src/shared/api/generated'

export default defineConfig({
  helpdesk: {
    input,
    output: {
      client: 'react-query',
      httpClient: 'fetch',
      target: `${generated}/client/index.ts`,
      schemas: `${generated}/client/models`,
      clean: true,
      override: {
        fetch: {
          forceSuccessResponse: true,
          includeHttpResponseReturnType: false,
        },
      },
    },
  },
  validation: {
    input,
    output: {
      client: 'zod',
      target: `${generated}/schemas.ts`,
    },
  },
})
