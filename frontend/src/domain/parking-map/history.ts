import { parkingMapFingerprint } from "./schema";
import type {
  ParkingMapDocument,
  ParkingMapReadableDocument,
} from "./types";

export interface ParkingMapHistory<
  TDocument extends ParkingMapReadableDocument = ParkingMapDocument,
> {
  past: TDocument[];
  present: TDocument;
  future: TDocument[];
}

function cloneDocument<TDocument extends ParkingMapReadableDocument>(
  document: TDocument,
): TDocument {
  return JSON.parse(JSON.stringify(document)) as TDocument;
}

export function createParkingMapHistory<TDocument extends ParkingMapReadableDocument>(
  document: TDocument,
): ParkingMapHistory<TDocument> {
  return {
    past: [],
    present: cloneDocument(document),
    future: [],
  };
}

export function commitParkingMapHistory<TDocument extends ParkingMapReadableDocument>(
  history: ParkingMapHistory<TDocument>,
  document: TDocument,
  maximumEntries = 50,
): ParkingMapHistory<TDocument> {
  if (
    parkingMapFingerprint(history.present) === parkingMapFingerprint(document)
  ) {
    return history;
  }
  return {
    past: [
      ...history.past,
      cloneDocument(history.present),
    ].slice(-maximumEntries),
    present: cloneDocument(document),
    future: [],
  };
}

export function undoParkingMapHistory<TDocument extends ParkingMapReadableDocument>(
  history: ParkingMapHistory<TDocument>,
): ParkingMapHistory<TDocument> {
  const previous = history.past[history.past.length - 1];
  if (!previous) return history;
  return {
    past: history.past.slice(0, -1),
    present: cloneDocument(previous),
    future: [cloneDocument(history.present), ...history.future],
  };
}

export function redoParkingMapHistory<TDocument extends ParkingMapReadableDocument>(
  history: ParkingMapHistory<TDocument>,
): ParkingMapHistory<TDocument> {
  const next = history.future[0];
  if (!next) return history;
  return {
    past: [...history.past, cloneDocument(history.present)],
    present: cloneDocument(next),
    future: history.future.slice(1),
  };
}
