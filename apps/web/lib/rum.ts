import { init as initElasticApm, type ApmBase } from "@elastic/apm-rum";

let rum: ApmBase | null = null;
let lastRouteTransaction: ReturnType<ApmBase["startTransaction"]> | undefined;

function rumEnabled(): boolean {
  return process.env.NEXT_PUBLIC_ELASTIC_RUM_ENABLED === "true";
}

export function initRum(): ApmBase | null {
  if (typeof window === "undefined" || !rumEnabled()) return null;
  if (rum) return rum;

  const serverUrl = process.env.NEXT_PUBLIC_ELASTIC_RUM_SERVER_URL;
  if (!serverUrl) return null;

  rum = initElasticApm({
    serviceName: process.env.NEXT_PUBLIC_ELASTIC_RUM_SERVICE_NAME ?? "skillradar-web",
    serverUrl,
    environment: process.env.NEXT_PUBLIC_ELASTIC_RUM_ENVIRONMENT ?? "local-demo",
    serviceVersion: process.env.NEXT_PUBLIC_ELASTIC_RUM_SERVICE_VERSION ?? "0.1.0",
    distributedTracingOrigins: [process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"],
    active: true,
    breakdownMetrics: true,
    pageLoadTransactionName: window.location.pathname || "/",
    disableInstrumentations: ["eventtarget"],
  });

  return rum;
}

export function captureRouteTransaction(path: string): void {
  const apm = initRum();
  if (!apm) return;

  lastRouteTransaction?.end();
  lastRouteTransaction = apm.startTransaction(path || "/", "route-change", { managed: true });
  window.setTimeout(() => {
    lastRouteTransaction?.end();
    lastRouteTransaction = undefined;
  }, 0);
}
