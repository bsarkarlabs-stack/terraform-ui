import { describe, expect, it } from "vitest";
import {
  canCancel,
  canQueue,
  canRun,
  jobStatusLabel,
  runReasonLabel,
  type BackgroundJob,
} from "./background-job";

function job(status: string): BackgroundJob {
  return { job_id: "j1", status, finished_at: null, attempts: [] };
}

describe("background job actions follow the job state", () => {
  it("queues when there is no job, and after a job has finished", () => {
    expect(canQueue(null)).toBe(true);
    expect(canQueue(job("succeeded"))).toBe(true);
    expect(canQueue(job("failed"))).toBe(true);
    expect(canQueue(job("cancelled"))).toBe(true);
  });

  it("does not queue while a job is queued or running", () => {
    expect(canQueue(job("queued"))).toBe(false);
    expect(canQueue(job("running"))).toBe(false);
  });

  it("runs and cancels only a queued job", () => {
    expect(canRun(job("queued"))).toBe(true);
    expect(canCancel(job("queued"))).toBe(true);
    for (const status of ["running", "succeeded", "failed", "cancelled"]) {
      expect(canRun(job(status))).toBe(false);
      expect(canCancel(job(status))).toBe(false);
    }
    expect(canRun(null)).toBe(false);
    expect(canCancel(null)).toBe(false);
  });
});

describe("labels", () => {
  it("labels each known status and shows an unknown one as unknown", () => {
    expect(jobStatusLabel("queued")).toBe("Queued");
    expect(jobStatusLabel("cancelled")).toBe("Cancelled");
    expect(jobStatusLabel("weird")).toBe("Unknown");
  });

  it("explains the not-configured run reason and never shows an unknown reason as raw text", () => {
    expect(runReasonLabel("NotConfigured")).toContain("No background executor");
    expect(runReasonLabel("some raw server text")).toBe("The job did not start.");
  });
});
