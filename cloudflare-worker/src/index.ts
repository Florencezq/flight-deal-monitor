const GITHUB_API_VERSION = "2026-03-10";
const REQUEST_TIMEOUT_MS = 15_000;

export async function dispatchWorkflow(
  env: Env,
  fetcher: typeof fetch = fetch,
): Promise<void> {
  const workflow = encodeURIComponent(env.GITHUB_WORKFLOW);
  const url =
    `https://api.github.com/repos/${encodeURIComponent(env.GITHUB_OWNER)}/` +
    `${encodeURIComponent(env.GITHUB_REPO)}/actions/workflows/${workflow}/dispatches`;

  const response = await fetcher(url, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      "Content-Type": "application/json",
      "User-Agent": "cheapflight-cloudflare-trigger",
      "X-GitHub-Api-Version": GITHUB_API_VERSION,
    },
    body: JSON.stringify({ ref: env.GITHUB_REF }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });

  if (!response.ok) {
    const responseBody = (await response.text()).slice(0, 1_000);
    throw new Error(
      `GitHub workflow dispatch failed: HTTP ${response.status} ${responseBody}`,
    );
  }

  console.log(
    JSON.stringify({
      event: "github_workflow_dispatched",
      repository: `${env.GITHUB_OWNER}/${env.GITHUB_REPO}`,
      workflow: env.GITHUB_WORKFLOW,
      ref: env.GITHUB_REF,
      status: response.status,
    }),
  );
}

export default {
  async scheduled(
    controller: ScheduledController,
    env: Env,
    _ctx: ExecutionContext,
  ): Promise<void> {
    try {
      await dispatchWorkflow(env);
    } catch (error) {
      console.error(
        JSON.stringify({
          event: "github_workflow_dispatch_failed",
          cron: controller.cron,
          scheduledTime: controller.scheduledTime,
          error: error instanceof Error ? error.message : String(error),
        }),
      );
      throw error;
    }
  },
} satisfies ExportedHandler<Env>;
