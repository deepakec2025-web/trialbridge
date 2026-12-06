"use client";

import Link from "next/link";
import { ArrowRight, Beaker, ClipboardList, FlaskConical, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { DistributionChart } from "@/components/data-chart";
import {
  buttonClass,
  Card,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
} from "@/components/ui";
import type { Cohort, JsonRecord, MatchingRunListItem, Page } from "@/lib/types";

type DashboardData = {
  cohorts?: Page<Cohort>;
  runs?: Page<MatchingRunListItem>;
  recruitment?: JsonRecord;
  queue?: Page<JsonRecord>;
  actions?: Page<JsonRecord>;
};

export default function OverviewPage() {
  const [data, setData] = useState<DashboardData>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const results = await Promise.allSettled([
      api.synthetic.list(),
      api.matching.list(),
      api.recruitment.dashboard(),
      api.operations.queue(""),
      api.operations.actions(""),
    ]);
    const labels = ["cohorts", "matching", "recruitment", "queue", "actions"];
    const next: DashboardData = {};
    const failures: string[] = [];
    results.forEach((result, index) => {
      if (result.status === "rejected") {
        failures.push(`${labels[index]}: ${result.reason instanceof Error ? result.reason.message : "request failed"}`);
        return;
      }
      if (index === 0) next.cohorts = result.value as Page<Cohort>;
      if (index === 1) next.runs = result.value as Page<MatchingRunListItem>;
      if (index === 2) next.recruitment = result.value as JsonRecord;
      if (index === 3) next.queue = result.value as Page<JsonRecord>;
      if (index === 4) next.actions = result.value as Page<JsonRecord>;
    });
    setData(next);
    setError(failures.length ? failures.join(" ") : "");
    setLoading(false);
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const matchingCounts = (data.runs?.items ?? []).reduce(
    (acc, run) => {
      Object.entries(run.overall_counts).forEach(([key, value]) => {
        acc[key] = (acc[key] ?? 0) + Number(value);
      });
      return acc;
    },
    {} as Record<string, number>,
  );
  const workflow = data.recruitment ?? {};
  const openQueue = (data.queue?.items ?? []).filter(
    (item) => item.review_status !== "REVIEWED",
  ).length;
  const openActions = (data.actions?.items ?? []).filter(
    (item) => item.status !== "COMPLETED" && item.status !== "CANCELLED",
  ).length;
  const listedProfiles = (data.cohorts?.items ?? []).reduce(
    (sum, cohort) => sum + cohort.generated_patient_count,
    0,
  );

  return (
    <>
      <PageHeader
        title="Research operations overview"
        description="Live summary assembled from persisted TrialBridge synthetic cohorts, matching runs, simulated recruitment records, review items, and actions."
        actions={
          <Link href="/trial-discovery" className={buttonClass}>
            Discover a trial <ArrowRight className="size-4" />
          </Link>
        }
      />
      {loading && <LoadingState label="Loading overview data..." />}
      {error && <ErrorState message={error} />}
      {!loading && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard label="Synthetic cohorts" value={data.cohorts?.total ?? 0} detail="Stored cohorts" />
            <MetricCard label="Profiles in listed cohorts" value={listedProfiles} detail="Current cohort page only" />
            <MetricCard label="Matching runs" value={data.runs?.total ?? 0} detail="Persisted runs" />
            <MetricCard label="Open reviewer actions" value={openQueue + openActions} detail={`${openQueue} queue · ${openActions} actions`} />
          </div>
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <DistributionChart
              kind="pie"
              title="Matching outcome distribution"
              description="Counts summed across the latest persisted matching-run page."
              data={Object.entries(matchingCounts).map(([name, value]) => ({ name, value }))}
            />
            <DistributionChart
              title="Recruitment workflow distribution"
              description="Current saved Module 5 simulated workflow counts."
              data={[
                { name: "Identified", value: Number(workflow.identified ?? 0) },
                { name: "Invited", value: Number(workflow.invitations_simulated ?? 0) },
                { name: "Pending", value: Number(workflow.questionnaires_pending ?? 0) },
                { name: "Completed", value: Number(workflow.questionnaires_completed ?? 0) },
                { name: "Not proceeding", value: Number(workflow.not_proceeding ?? 0) },
                { name: "Withdrawn", value: Number(workflow.withdrawn_from_simulation ?? 0) },
              ]}
            />
            <DistributionChart
              title="Pre-screening completion status"
              description="Saved pending and completed simulated questionnaire records."
              data={[
                { name: "Pending", value: Number(workflow.questionnaires_pending ?? 0) },
                { name: "Completed", value: Number(workflow.questionnaires_completed ?? 0) },
                { name: "Review", value: Number(workflow.assessments_requiring_review ?? 0) },
              ]}
            />
            <DistributionChart
              title="Open versus completed actions"
              description="Saved recruitment action and review records."
              data={[
                { name: "Open", value: openActions + openQueue },
                {
                  name: "Completed",
                  value:
                    (data.actions?.items ?? []).filter((item) => item.status === "COMPLETED").length +
                    (data.queue?.items ?? []).filter((item) => item.review_status === "REVIEWED").length,
                },
              ]}
            />
          </div>
          <Card
            className="mt-6"
            title="Start a research workflow"
            description="Every stage remains synthetic, auditable, and dependent on backend source records."
          >
            <div className="grid gap-3 md:grid-cols-3">
              {[
                { href: "/trial-discovery", title: "Discover trials", text: "Search public ClinicalTrials.gov records through the backend.", icon: Beaker },
                { href: "/synthetic-lab", title: "Create synthetic cohort", text: "Generate fictional patient profiles with explicit provenance.", icon: FlaskConical },
                { href: "/matching", title: "Run matching", text: "Use the deterministic backend evaluator and inspect explanations.", icon: Users },
              ].map(({ href, title, text, icon: Icon }) => (
                <Link key={href} href={href} className="rounded-lg border border-slate-200 p-4 hover:border-teal-300 hover:bg-teal-50/40">
                  <Icon className="size-5 text-teal-700" />
                  <p className="mt-3 font-semibold text-slate-900">{title}</p>
                  <p className="mt-1 text-sm leading-5 text-slate-500">{text}</p>
                </Link>
              ))}
            </div>
          </Card>
        </>
      )}
      <div className="mt-6 flex items-center gap-2 text-xs text-slate-500">
        <ClipboardList className="size-4" />
        Metrics are omitted or shown as zero only where supported by an actual API response.
      </div>
    </>
  );
}
