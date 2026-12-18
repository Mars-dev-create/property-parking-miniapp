export type CapabilityRefreshHandler = () => Promise<void>;

let capabilityRefreshHandler: CapabilityRefreshHandler | null = null;
let capabilityRefreshInFlight: Promise<void> | null = null;

export function setCapabilityRefreshHandler(
  handler: CapabilityRefreshHandler | null,
) {
  capabilityRefreshHandler = handler;
}

export function refreshCapabilitiesOnce(): Promise<void> {
  if (!capabilityRefreshHandler) {
    return Promise.resolve();
  }
  if (!capabilityRefreshInFlight) {
    capabilityRefreshInFlight = capabilityRefreshHandler().finally(() => {
      capabilityRefreshInFlight = null;
    });
  }
  return capabilityRefreshInFlight;
}
