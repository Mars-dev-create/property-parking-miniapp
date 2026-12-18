export type SessionRefreshHandler = () => Promise<boolean>;

let refreshHandler: SessionRefreshHandler | null = null;
let refreshInFlight: Promise<boolean> | null = null;

export function setSessionRefreshHandler(handler: SessionRefreshHandler | null) {
  refreshHandler = handler;
}

export function refreshSessionOnce(): Promise<boolean> {
  if (!refreshHandler) {
    return Promise.resolve(false);
  }
  if (!refreshInFlight) {
    refreshInFlight = refreshHandler().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}
