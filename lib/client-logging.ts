type ClientLogLevel = "info" | "error";

export function logClientEvent(
  level: ClientLogLevel,
  module: string,
  event: string,
  context: Record<string, string | number>
) {
  const entry = JSON.stringify({
    timestamp: new Date().toISOString(),
    level: level.toUpperCase(),
    logger: module,
    event,
    context,
  });
  if (level === "error") {
    console.error(entry);
  } else {
    console.info(entry);
  }
}
