import { describe, expect, it, vi } from "vitest";

import { dispatchWorkflow } from "../src/index";

const env: Env = {
  GITHUB_OWNER: "Florencezq",
  GITHUB_REPO: "flight-deal-monitor",
  GITHUB_WORKFLOW: "monitor.yml",
  GITHUB_REF: "main",
  GITHUB_TOKEN: "test-token",
};

describe("dispatchWorkflow", () => {
  it("dispatches the main workflow with the GitHub token", async () => {
    const fetcher = vi.fn<typeof fetch>().mockResolvedValue(
      new Response(null, { status: 200 }),
    );

    await dispatchWorkflow(env, fetcher);

    expect(fetcher).toHaveBeenCalledOnce();
    const [url, init] = fetcher.mock.calls[0];
    expect(url).toBe(
      "https://api.github.com/repos/Florencezq/flight-deal-monitor/actions/workflows/monitor.yml/dispatches",
    );
    expect(init?.method).toBe("POST");
    expect(init?.headers).toMatchObject({
      Authorization: "Bearer test-token",
      "X-GitHub-Api-Version": "2026-03-10",
    });
    expect(init?.body).toBe(JSON.stringify({ ref: "main" }));
  });

  it("throws a bounded error when GitHub rejects the dispatch", async () => {
    const fetcher = vi.fn<typeof fetch>().mockResolvedValue(
      new Response('{"message":"Bad credentials"}', { status: 401 }),
    );

    await expect(dispatchWorkflow(env, fetcher)).rejects.toThrow(
      "HTTP 401",
    );
  });
});
