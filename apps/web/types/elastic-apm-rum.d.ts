declare module "@elastic/apm-rum" {
  export type Transaction = {
    end: () => void;
  };

  export type ApmBase = {
    startTransaction: (name: string, type: string, options?: Record<string, unknown>) => Transaction | undefined;
  };

  export function init(config: Record<string, unknown>): ApmBase;
}
