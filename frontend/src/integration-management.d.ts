export function integrationCategory(id: string): string;
export function connectorAccess(server: {
  id: string;
  enabled: boolean;
  args: string[];
  url?: string;
  env?: Record<string, string>;
}, health: string): [string, string, string] | null;
