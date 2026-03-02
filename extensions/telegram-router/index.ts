import { spawn } from "node:child_process";
import type { OpenClawPluginApi } from "openclaw/plugin-sdk";

let routerProcess: ReturnType<typeof spawn> | null = null;

const plugin = {
  id: "telegram-router",
  name: "Telegram Router",
  description: "Routes Telegram messages between agents via @mention",
  configSchema: { type: "object" as const, additionalProperties: false as const, properties: {} },
  register(api: OpenClawPluginApi) {
    api.registerService({
      id: "telegram-router",
      start: async (ctx) => {
        const routerDir = `${process.env.HOME}/.openclaw/router`;
        ctx.logger.info(`Starting telegram router from ${routerDir}`);

        const python = `${routerDir}/.venv/bin/python3`;
        routerProcess = spawn(python, ["router.py"], {
          cwd: routerDir,
          stdio: ["ignore", "pipe", "pipe"],
          env: { ...process.env },
        });

        routerProcess.stdout?.on("data", (data: Buffer) => {
          for (const line of data.toString().trim().split("\n")) {
            ctx.logger.info(`[router] ${line}`);
          }
        });

        routerProcess.stderr?.on("data", (data: Buffer) => {
          for (const line of data.toString().trim().split("\n")) {
            ctx.logger.error(`[router] ${line}`);
          }
        });

        routerProcess.on("exit", (code) => {
          ctx.logger.info(`Router exited with code ${code}`);
          routerProcess = null;
        });
      },
      stop: async (ctx) => {
        if (routerProcess) {
          ctx.logger.info("Stopping telegram router");
          routerProcess.kill("SIGTERM");
          routerProcess = null;
        }
      },
    });
  },
};

export default plugin;
