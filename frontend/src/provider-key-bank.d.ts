import type { SavedKeyTestResult } from "./settings";

export function refreshExternalKeySummaries(config: Record<string, any>): void;
export function testAllLocalProviderKeys(repair?: boolean): Promise<SavedKeyTestResult[]>;
