import type { ParkingMapEditorDocument } from "../types";

export interface ParkingMapCommand {
  id: string;
  label: string;
  apply: (document: ParkingMapEditorDocument) => ParkingMapEditorDocument;
}

export interface ExecutedParkingMapCommand {
  command: ParkingMapCommand;
  before: ParkingMapEditorDocument;
  after: ParkingMapEditorDocument;
}
