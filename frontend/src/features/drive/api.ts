import { apiDelete, apiGet, apiPatch, apiPost } from "@/api/client";
import type {
  BusinessUnit,
  DriveFileInfo,
  DriveSourceInfo,
  DriveStatusInfo,
} from "@/api/types";

export const getDriveStatus = () => apiGet<DriveStatusInfo>("/drive/status");

export const listDriveSources = () =>
  apiGet<DriveSourceInfo[]>("/drive/sources");

export const addDriveSource = (url: string, business_unit: BusinessUnit) =>
  apiPost<DriveSourceInfo>("/drive/sources", { url, business_unit });

export const updateDriveSource = (
  id: string,
  change: { business_unit?: BusinessUnit; enabled?: boolean },
) => apiPatch<DriveSourceInfo>(`/drive/sources/${id}`, change);

export const removeDriveSource = (id: string) =>
  apiDelete<{ documents_removed: number }>(`/drive/sources/${id}`);

export const listDriveFiles = (sourceId: string) =>
  apiGet<DriveFileInfo[]>(`/drive/sources/${sourceId}/files`);

export const excludeDriveFile = (fileId: string) =>
  apiPost<DriveFileInfo>(`/drive/files/${fileId}/exclude`);

export const includeDriveFile = (fileId: string) =>
  apiPost<DriveFileInfo>(`/drive/files/${fileId}/include`);

// Stops the check that is waiting or running. A running one ends after the file it is on and keeps
// everything it has read; the rest is read by the next check.
export const stopDriveSync = () =>
  apiPost<{ outcome: "none" | "withdrawn" | "stopping" | "closed" }>(
    "/drive/sync/stop",
  );

// `googleAccessToken`: the person's own read-only Google access, when the server reads Drive with
// it (DRIVE_ACCESS=user). Sent once, for this check only.
export const startDriveSync = (sourceId?: string) =>
  apiPost<{ job_id: string }>(
    sourceId ? `/drive/sync?source_id=${sourceId}` : "/drive/sync",
  );

// The one-time code from Google's window: the server keeps the read-only permission it gives.
export const connectDrive = (code: string) =>
  apiPost<{ email: string }>("/drive/connection", { code });
