export type ApiRequestContext = {
  accessToken: string | null;
  tenantId: string | null;
  communityId: string | null;
};

type ApiContextProvider = () => ApiRequestContext;

const emptyContext: ApiRequestContext = {
  accessToken: null,
  tenantId: null,
  communityId: null,
};

let contextProvider: ApiContextProvider = () => emptyContext;

export function setApiContextProvider(provider: ApiContextProvider) {
  contextProvider = provider;
}

export function getApiRequestContext(): ApiRequestContext {
  return contextProvider();
}
