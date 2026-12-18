export type AuthenticationRequiredHandler = () => void;

let authenticationRequiredHandler: AuthenticationRequiredHandler | null = null;
let authenticationRequiredNotified = false;

export function setAuthenticationRequiredHandler(
  handler: AuthenticationRequiredHandler | null,
) {
  authenticationRequiredHandler = handler;
}

export function notifyAuthenticationRequired() {
  if (authenticationRequiredNotified || !authenticationRequiredHandler) return;
  authenticationRequiredNotified = true;
  authenticationRequiredHandler();
}

export function resetAuthenticationRequiredNotification() {
  authenticationRequiredNotified = false;
}
