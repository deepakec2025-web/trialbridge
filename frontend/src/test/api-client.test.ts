import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api-client";
import { jsonResponse } from "@/test/helpers";

describe("API client", () => {
  afterEach(() => vi.restoreAllMocks());

  it("sends JSON operations through the centralized client", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(jsonResponse({ items: [], page: 1, page_size: 20, total: 0 }));

    await api.operations.actions("NCT12345678");

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining(
        "/backend-api/api/recruitment-operations/actions?nct_id=NCT12345678&page_size=100",
      ),
      expect.objectContaining({ headers: expect.objectContaining({ Accept: "application/json" }), cache: "no-store" }),
    );
  });

  it("formats structured HTTP errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse(
        { detail: { code: "trial_not_found", message: "The trial was not found." } },
        404,
      ),
    );

    await expect(api.trials.get("NCT12345678")).rejects.toMatchObject({
      name: "ApiError",
      message: "The trial was not found.",
      code: "trial_not_found",
      status: 404,
    });
  });

  it("formats network errors without leaking a false success", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("failed"));
    await expect(api.health()).rejects.toThrow("Cannot reach the TrialBridge backend");
  });

  it("persists recruitment writes and snapshot comparisons", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      jsonResponse({ data: { id: 1 } }, 201),
    );

    await api.operations.createAction({
      nct_id: "NCT12345678",
      title: "Review queue",
      description: "Review synthetic records.",
      priority: "HIGH",
    });
    await api.operations.updateQueueStatus(4, {
      status: "REVIEWED",
      note: "Reviewed.",
    });
    await api.operations.compareSnapshots(1, 2);

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url: String(url),
      method: init?.method,
      body: JSON.parse(String(init?.body)),
    }));
    expect(calls).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          url: expect.stringContaining("/actions"),
          method: "POST",
          body: expect.objectContaining({ title: "Review queue" }),
        }),
        expect.objectContaining({
          url: expect.stringContaining("/review-queue/4/status"),
          method: "PATCH",
          body: expect.objectContaining({ status: "REVIEWED" }),
        }),
        expect.objectContaining({
          url: expect.stringContaining("/snapshots/compare"),
          method: "POST",
          body: { previous_snapshot_id: 1, current_snapshot_id: 2 },
        }),
      ]),
    );
  });
});
