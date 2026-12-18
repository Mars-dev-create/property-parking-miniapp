export const SELECTION_PANEL_DRAG_THRESHOLD_PX = 28;

export function resolveSelectionPanelCollapsed(
  currentlyCollapsed: boolean,
  verticalDelta: number,
): boolean {
  if (verticalDelta >= SELECTION_PANEL_DRAG_THRESHOLD_PX) return true;
  if (verticalDelta <= -SELECTION_PANEL_DRAG_THRESHOLD_PX) return false;
  return currentlyCollapsed;
}
