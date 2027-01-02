// Entry point of the host loop. It also reports errors that occur while main.mts starts.
import { installRedactedConsole, redact } from "./redact.mts";

installRedactedConsole();

let reporting = false;
async function reportCrash(error: unknown): Promise<void> {
  if (reporting) return;
  reporting = true;
  const text = error instanceof Error ? (error.stack ?? String(error)) : String(error);
  console.error(redact("Loop crashed: " + text));
  process.exitCode = 1;
  const url = process.env.LOOP_WEBHOOK_URL ?? "";
  const key = process.env.LOOP_WEBHOOK_KEY ?? "";
  if (url && key) {
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + key,
        },
        body: JSON.stringify({
          source: "sandcastle-loop",
          project: process.env.PROJECT ?? process.cwd().split("/").pop() ?? "project",
          event: "loop_crashed",
          at: new Date().toISOString(),
        }),
        signal: AbortSignal.timeout(20_000),
      });
      console.log("Event loop_crashed sent: HTTP " + res.status + ".");
    } catch (e) {
      console.log(redact("Event loop_crashed not sent: " + String(e)));
    }
  } else {
    console.log("Webhook values are missing. Event loop_crashed is not sent.");
  }
  process.exit(1);
}

process.on("uncaughtException", (error) => { void reportCrash(error); });
process.on("unhandledRejection", (error) => { void reportCrash(error); });

try {
  await import("./main.mts");
} catch (error) {
  await reportCrash(error);
}
