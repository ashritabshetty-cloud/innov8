import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Clock,
  Cpu,
  Edit3,
  Eye,
  Filter,
  HardDrive,
  Layers,
  Leaf,
  Play,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
  XCircle,
  Zap,
} from "lucide-react";
import { FallbackBanner } from "@/components/FallbackBanner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { KpiSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST } from "@/lib/utils";
import type { DataCenter, DataSourceMeta, Workload } from "@/types/greensched";

const ZONES = ["ALL", "IN-SO", "IN-WE", "IN-NO", "IN-EA", "IN-NE"];

function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

interface WorkloadFormState {
  name: string;
  workloadType: string;
  priority: string;
  computeUnits: number;
  memoryGb: number;
  powerKw: number;
  durationHours: number;
  earliestStart: string;
  deadline: string;
  maxLatencyMs: number;
  eligibleZone: string;
  preferredDcId: string;
  isFlexible: boolean;
}

export function WorkloadsPage() {
  const { settings } = useAppContext();

  const [workloads, setWorkloads] = useState<Workload[]>([]);
  const [datacenters, setDatacenters] = useState<DataCenter[]>([]);
  const [sourceMeta, setSourceMeta] = useState<DataSourceMeta | null>(null);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [flexFilter, setFlexFilter] = useState("ALL");

  // Modal / Drawer state
  const [formOpen, setFormOpen] = useState(false);
  const [editingWorkload, setEditingWorkload] = useState<Workload | null>(null);
  const [viewingWorkload, setViewingWorkload] = useState<Workload | null>(null);

  const buildDefaultForm = useCallback((): WorkloadFormState => {
    const start = new Date();
    start.setMinutes(0, 0, 0);
    const end = new Date(start.getTime() + 24 * 3600 * 1000);
    return {
      name: "BharatGPT Eval Cluster Job",
      workloadType: "ai_training",
      priority: settings.defaultPriority,
      computeUnits: 64,
      memoryGb: 128,
      powerKw: 120,
      durationHours: 4,
      earliestStart: toLocalInputValue(start),
      deadline: toLocalInputValue(end),
      maxLatencyMs: settings.defaultMaxLatencyMs,
      eligibleZone: "ALL",
      preferredDcId: "",
      isFlexible: settings.defaultFlexible,
    };
  }, [settings.defaultFlexible, settings.defaultMaxLatencyMs, settings.defaultPriority]);

  const [form, setForm] = useState<WorkloadFormState>(buildDefaultForm);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [wlRes, dcRes] = await Promise.all([api.getWorkloads(), api.getDataCenters()]);
      setWorkloads(wlRes.items);
      setSourceMeta(wlRes.source_meta);
      setDatacenters(dcRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workloads.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const openAddModal = () => {
    setEditingWorkload(null);
    setForm(buildDefaultForm());
    setFormOpen(true);
  };

  const openEditModal = (w: Workload) => {
    setEditingWorkload(w);
    setForm({
      name: w.name,
      workloadType: w.workload_type,
      priority: w.priority,
      computeUnits: w.required_compute_units,
      memoryGb: w.ram_gb_required,
      powerKw: w.estimated_power_kw,
      durationHours: w.duration_hours,
      earliestStart: toLocalInputValue(new Date(w.earliest_start)),
      deadline: toLocalInputValue(new Date(w.deadline)),
      maxLatencyMs: w.max_latency_ms,
      eligibleZone: w.eligible_zones?.[0] || "ALL",
      preferredDcId: w.preferred_datacenter_id ? String(w.preferred_datacenter_id) : "",
      isFlexible: w.is_interruptible,
    });
    setFormOpen(true);
  };

  const handleSaveWorkload = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    const payload = {
      name: form.name.trim(),
      workload_type: form.workloadType,
      priority: form.priority,
      required_compute_units: Number(form.computeUnits),
      ram_gb_required: Number(form.memoryGb),
      estimated_power_kw: Number(form.powerKw),
      duration_hours: Number(form.durationHours),
      earliest_start: new Date(form.earliestStart).toISOString(),
      deadline: new Date(form.deadline).toISOString(),
      max_latency_ms: Number(form.maxLatencyMs),
      eligible_zones: [form.eligibleZone],
      preferred_datacenter_id: form.preferredDcId ? Number(form.preferredDcId) : null,
      is_interruptible: form.isFlexible,
      auto_schedule: form.isFlexible,
    };

    try {
      let saved: Workload;
      if (editingWorkload) {
        saved = await api.replaceWorkload(editingWorkload.id, payload);
        setToast(`Updated and re-optimized "${saved.name}".`);
      } else {
        saved = await api.createWorkload(payload);
        setToast(`Created workload "${saved.name}".`);
      }
      setFormOpen(false);
      setEditingWorkload(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save workload.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (w: Workload) => {
    setError(null);
    try {
      await api.deleteWorkload(w.id);
      if (viewingWorkload?.id === w.id) setViewingWorkload(null);
      setToast(`Deleted "${w.name}".`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete workload.");
    }
  };

  const handleStatusChange = async (w: Workload, newStatus: string) => {
    setError(null);
    try {
      const updated = await api.updateWorkloadStatus(w.id, newStatus);
      if (viewingWorkload?.id === w.id) setViewingWorkload(updated);
      setToast(`Marked "${w.name}" as ${newStatus}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to change workload status.");
    }
  };

  const filtered = useMemo(() => {
    return workloads.filter((w) => {
      if (
        searchQuery.trim() &&
        !w.name.toLowerCase().includes(searchQuery.trim().toLowerCase()) &&
        !(w.assigned_datacenter_code || "").toLowerCase().includes(searchQuery.trim().toLowerCase())
      ) {
        return false;
      }
      if (statusFilter !== "ALL" && w.status !== statusFilter) return false;
      if (priorityFilter !== "ALL" && w.priority !== priorityFilter) return false;
      if (flexFilter === "flexible" && !w.is_interruptible) return false;
      if (flexFilter === "non_flexible" && w.is_interruptible) return false;
      return true;
    });
  }, [workloads, searchQuery, statusFilter, priorityFilter, flexFilter]);

  const summary = useMemo(() => {
    const flexibleCount = workloads.filter((w) => w.is_interruptible).length;
    const totalCpu = workloads.reduce((s, w) => s + w.required_compute_units, 0);
    const totalEnergyKwh = workloads.reduce(
      (s, w) => s + w.estimated_power_kw * w.duration_hours,
      0
    );
    return { flexibleCount, totalCpu, totalEnergyKwh };
  }, [workloads]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight text-white">
            Workload Management
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Configure CPU, memory, energy consumption, deadlines, priority, and flexibility flags across India clusters
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/scheduler">
            <Button variant="outline" size="sm">
              <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
              Open AI Scheduler
            </Button>
          </Link>
          <Button size="sm" onClick={openAddModal}>
            <Plus className="h-4 w-4" />
            Add Workload
          </Button>
        </div>
      </div>

      <FallbackBanner meta={sourceMeta} />

      {toast && (
        <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/15 px-4 py-3 text-xs font-medium text-emerald-200">
          {toast}
        </div>
      )}

      {error && (
        <ErrorState
          message={error}
          onRetry={loadData}
        />
      )}

      {/* Summary Strip */}
      {loading && workloads.length === 0 ? (
        <KpiSkeletonGrid count={4} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>Total Portfolio</span>
                <Layers className="h-4 w-4 text-cyan-400" />
              </CardDescription>
              <CardTitle className="text-2xl font-extrabold tabular-nums">
                {workloads.length} Jobs
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400">
              {summary.flexibleCount} flexible · {workloads.length - summary.flexibleCount} pinned
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>Total CPU Allocation</span>
                <Cpu className="h-4 w-4 text-emerald-400" />
              </CardDescription>
              <CardTitle className="text-2xl font-extrabold tabular-nums">
                {summary.totalCpu} vCPUs
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400">
              Across active &amp; scheduled queues
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>Estimated Energy Load</span>
                <Zap className="h-4 w-4 text-amber-400" />
              </CardDescription>
              <CardTitle className="text-2xl font-extrabold tabular-nums">
                {summary.totalEnergyKwh.toFixed(0)} kWh
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400">
              Power × execution duration
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>CO2 Savings Potential</span>
                <Leaf className="h-4 w-4 text-emerald-400" />
              </CardDescription>
              <CardTitle className="text-2xl font-extrabold text-emerald-400 tabular-nums">
                {workloads.reduce((s, w) => s + w.carbon_savings_kg, 0).toFixed(1)} kg
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400">
              Cumulative carbon avoided
            </CardContent>
          </Card>
        </div>
      )}

      {/* Search & Filters */}
      <Card>
        <CardHeader>
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle>Workloads Registry ({filtered.length})</CardTitle>
              <CardDescription>
                View, edit, transition lifecycle state, or inspect carbon optimization details
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <Input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search name or DC..."
                  className="h-9 w-52 pl-9 text-xs"
                />
              </div>
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="h-9 w-32 text-xs"
              >
                <option value="ALL">All Status</option>
                <option value="pending">Pending</option>
                <option value="scheduled">Scheduled</option>
                <option value="running">Running</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </Select>
              <Select
                value={priorityFilter}
                onChange={(e) => setPriorityFilter(e.target.value)}
                className="h-9 w-32 text-xs"
              >
                <option value="ALL">All Priorities</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>
              <Select
                value={flexFilter}
                onChange={(e) => setFlexFilter(e.target.value)}
                className="h-9 w-36 text-xs"
              >
                <option value="ALL">All Flexibility</option>
                <option value="flexible">Flexible Only</option>
                <option value="non_flexible">Non-Flexible</option>
              </Select>
            </div>
          </div>
        </CardHeader>

        <CardContent>
          {filtered.length === 0 ? (
            <EmptyState
              icon={<Filter className="h-6 w-6" />}
              title="No Workloads Match Your Filters"
              description="Adjust your search query or filters, or add a new compute workload to schedule."
              action={
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setSearchQuery("");
                      setStatusFilter("ALL");
                      setPriorityFilter("ALL");
                      setFlexFilter("ALL");
                    }}
                  >
                    Reset Filters
                  </Button>
                  <Button size="sm" onClick={openAddModal}>
                    <Plus className="h-3.5 w-3.5" /> Add Workload
                  </Button>
                </div>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-white/10 text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="py-3 pr-4">Workload</th>
                    <th className="py-3 pr-4">Priority &amp; Flex</th>
                    <th className="py-3 pr-4">CPU / Memory</th>
                    <th className="py-3 pr-4">Duration &amp; Energy</th>
                    <th className="py-3 pr-4">Deadline</th>
                    <th className="py-3 pr-4">Assigned DC</th>
                    <th className="py-3 pr-4">CO2 Saved</th>
                    <th className="py-3 pr-4">Status</th>
                    <th className="py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {filtered.map((w) => {
                    const memGb = w.ram_gb_required;
                    const totalKwh = w.estimated_power_kw * w.duration_hours;
                    return (
                      <tr key={w.id} className="hover:bg-white/[0.03] transition-colors">
                        <td className="py-3.5 pr-4">
                          <div className="font-semibold text-sm text-white">{w.name}</div>
                          <div className="text-[11px] text-slate-400 capitalize">
                            {w.workload_type.replace(/_/g, " ")}
                          </div>
                        </td>
                        <td className="py-3.5 pr-4">
                          <div className="flex flex-col gap-1 items-start">
                            <Badge
                              variant={
                                w.priority === "high"
                                  ? "danger"
                                  : w.priority === "medium"
                                  ? "warning"
                                  : "secondary"
                              }
                            >
                              {w.priority}
                            </Badge>
                            <span
                              className={`text-[10px] font-medium ${
                                w.is_interruptible ? "text-emerald-400" : "text-slate-400"
                              }`}
                            >
                              {w.is_interruptible ? "Flexible" : "Non-Flexible"}
                            </span>
                          </div>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums">
                          <div className="text-slate-200 font-medium">
                            {w.required_compute_units} vCPUs
                          </div>
                          <div className="text-slate-400">{memGb} GB RAM</div>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums">
                          <div className="text-slate-200 font-medium">{w.duration_hours} hrs</div>
                          <div className="text-cyan-300">
                            {w.estimated_power_kw} kW ({totalKwh.toFixed(0)} kWh)
                          </div>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums text-slate-300">
                          {formatIST(w.deadline, settings.timezone)}
                        </td>
                        <td className="py-3.5 pr-4">
                          <div className="font-medium text-white">
                            {w.assigned_datacenter_code || "Unassigned"}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {w.assigned_grid_zone || w.eligible_zones.join(", ")}
                          </div>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums">
                          <span className="font-bold text-emerald-400">
                            -{w.carbon_savings_kg.toFixed(1)} kg
                          </span>
                          <div className="text-[11px] text-slate-400">
                            {w.savings_pct.toFixed(1)}% cut
                          </div>
                        </td>
                        <td className="py-3.5 pr-4">
                          <Badge
                            variant={
                              w.status === "completed"
                                ? "default"
                                : w.status === "running"
                                ? "info"
                                : w.status === "cancelled"
                                ? "danger"
                                : "secondary"
                            }
                          >
                            {w.status}
                          </Badge>
                        </td>
                        <td className="py-3.5 text-right">
                          <div className="flex items-center justify-end gap-1">
                            <Button
                              size="icon"
                              variant="ghost"
                              title="View details"
                              onClick={() => setViewingWorkload(w)}
                            >
                              <Eye className="h-3.5 w-3.5 text-cyan-300" />
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              title="Edit workload"
                              onClick={() => openEditModal(w)}
                            >
                              <Edit3 className="h-3.5 w-3.5 text-slate-200" />
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              title="Delete workload"
                              onClick={() => handleDelete(w)}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Add / Edit Modal */}
      {formOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="glass-panel w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-3xl p-6 border-emerald-500/25">
            <div className="flex items-center justify-between border-b border-white/10 pb-4">
              <div>
                <h3 className="text-lg font-bold text-white">
                  {editingWorkload ? `Edit Workload: ${editingWorkload.name}` : "Add New Compute Workload"}
                </h3>
                <p className="text-xs text-slate-400">
                  Configure resource requirements, energy budget, deadline, and carbon flexibility
                </p>
              </div>
              <Button size="icon" variant="ghost" onClick={() => setFormOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>

            <form onSubmit={handleSaveWorkload} className="mt-5 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Workload Name
                  </label>
                  <Input
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Workload Type
                  </label>
                  <Select
                    value={form.workloadType}
                    onChange={(e) => setForm({ ...form, workloadType: e.target.value })}
                  >
                    <option value="ai_training">AI Training</option>
                    <option value="batch_etl">Batch ETL</option>
                    <option value="risk_simulation">Risk / Weather Simulation</option>
                    <option value="genomics_pipeline">Genomics Pipeline</option>
                    <option value="video_transcode">Video Transcoding</option>
                    <option value="ci_cd_build">CI/CD Build Farm</option>
                  </Select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Priority
                  </label>
                  <Select
                    value={form.priority}
                    onChange={(e) => setForm({ ...form, priority: e.target.value })}
                  >
                    <option value="low">Low (Max Carbon Flexibility)</option>
                    <option value="medium">Medium (Balanced SLA)</option>
                    <option value="high">High (Low Delay Penalty)</option>
                  </Select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    CPU Requirements (Compute Units / vCPUs)
                  </label>
                  <Input
                    type="number"
                    min={4}
                    max={512}
                    value={form.computeUnits}
                    onChange={(e) => setForm({ ...form, computeUnits: Number(e.target.value) })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Memory Requirements (GB RAM)
                  </label>
                  <Input
                    type="number"
                    min={8}
                    max={4096}
                    value={form.memoryGb}
                    onChange={(e) => setForm({ ...form, memoryGb: Number(e.target.value) })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Estimated Execution Duration (Hours)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    max={24}
                    value={form.durationHours}
                    onChange={(e) => setForm({ ...form, durationHours: Number(e.target.value) })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Power Draw (kW) — Total:{" "}
                    <span className="text-emerald-400">
                      {(form.powerKw * form.durationHours).toFixed(0)} kWh
                    </span>
                  </label>
                  <Input
                    type="number"
                    min={5}
                    max={2000}
                    value={form.powerKw}
                    onChange={(e) => setForm({ ...form, powerKw: Number(e.target.value) })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Earliest Start
                  </label>
                  <Input
                    type="datetime-local"
                    value={form.earliestStart}
                    onChange={(e) => setForm({ ...form, earliestStart: e.target.value })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Hard Deadline
                  </label>
                  <Input
                    type="datetime-local"
                    value={form.deadline}
                    onChange={(e) => setForm({ ...form, deadline: e.target.value })}
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Eligible Region
                  </label>
                  <Select
                    value={form.eligibleZone}
                    onChange={(e) => setForm({ ...form, eligibleZone: e.target.value })}
                  >
                    {ZONES.map((z) => (
                      <option key={z} value={z}>
                        {z === "ALL" ? "All India Regions" : z}
                      </option>
                    ))}
                  </Select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Max Network Latency (ms) &amp; Baseline DC
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      type="number"
                      min={10}
                      max={200}
                      value={form.maxLatencyMs}
                      onChange={(e) => setForm({ ...form, maxLatencyMs: Number(e.target.value) })}
                    />
                    <Select
                      value={form.preferredDcId}
                      onChange={(e) => setForm({ ...form, preferredDcId: e.target.value })}
                    >
                      <option value="">Nearest DC</option>
                      {datacenters.map((dc) => (
                        <option key={dc.id} value={dc.id}>
                          {dc.code}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>
              </div>

              {/* Flexibility Toggle */}
              <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-slate-950/60 p-4">
                <div>
                  <p className="text-sm font-semibold text-white">
                    Workload Scheduling Flexibility
                  </p>
                  <p className="text-xs text-slate-400">
                    {form.isFlexible
                      ? "Flexible: AI Scheduler can shift execution into lowest-carbon solar/wind windows."
                      : "Non-Flexible: Workload stays unshifted / pinned until manual dispatch."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, isFlexible: !form.isFlexible })}
                  className={`rounded-xl px-4 py-2 text-xs font-bold transition-all ${
                    form.isFlexible
                      ? "bg-emerald-500 text-slate-950"
                      : "border border-white/15 bg-slate-800 text-slate-300"
                  }`}
                >
                  {form.isFlexible ? "Flexible" : "Non-Flexible"}
                </button>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={submitting}>
                  <Sparkles className="h-4 w-4" />
                  {submitting
                    ? "Saving & Optimizing..."
                    : editingWorkload
                    ? "Save Changes"
                    : "Create & Schedule"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* View Workload Details Modal */}
      {viewingWorkload && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="glass-panel w-full max-w-xl rounded-3xl p-6 border-cyan-500/25 space-y-5">
            <div className="flex items-start justify-between border-b border-white/10 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <Badge variant={viewingWorkload.is_interruptible ? "default" : "secondary"}>
                    {viewingWorkload.is_interruptible ? "Flexible" : "Non-Flexible"}
                  </Badge>
                  <Badge variant="info">{viewingWorkload.priority} priority</Badge>
                </div>
                <h3 className="mt-2 text-lg font-bold text-white">{viewingWorkload.name}</h3>
                <p className="text-xs text-slate-400 capitalize">
                  {viewingWorkload.workload_type.replace(/_/g, " ")} · Status: {viewingWorkload.status}
                </p>
              </div>
              <Button size="icon" variant="ghost" onClick={() => setViewingWorkload(null)}>
                <X className="h-4 w-4" />
              </Button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
              <div className="rounded-xl border border-white/10 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1 text-slate-400">
                  <Cpu className="h-3.5 w-3.5 text-cyan-400" /> CPU
                </div>
                <p className="mt-1 font-bold text-white tabular-nums">
                  {viewingWorkload.required_compute_units} vCPUs
                </p>
              </div>
              <div className="rounded-xl border border-white/10 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1 text-slate-400">
                  <HardDrive className="h-3.5 w-3.5 text-cyan-400" /> Memory
                </div>
                <p className="mt-1 font-bold text-white tabular-nums">
                  {viewingWorkload.ram_gb_required} GB
                </p>
              </div>
              <div className="rounded-xl border border-white/10 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1 text-slate-400">
                  <Clock className="h-3.5 w-3.5 text-amber-400" /> Duration
                </div>
                <p className="mt-1 font-bold text-white tabular-nums">
                  {viewingWorkload.duration_hours} hrs
                </p>
              </div>
              <div className="rounded-xl border border-white/10 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1 text-slate-400">
                  <Zap className="h-3.5 w-3.5 text-emerald-400" /> Energy
                </div>
                <p className="mt-1 font-bold text-white tabular-nums">
                  {(viewingWorkload.estimated_power_kw * viewingWorkload.duration_hours).toFixed(0)} kWh
                </p>
              </div>
            </div>

            <div className="rounded-2xl border border-white/10 bg-slate-950/60 p-4 text-xs space-y-2">
              <div className="flex justify-between">
                <span className="text-slate-400">Assigned Data Centre</span>
                <span className="font-semibold text-white">
                  {viewingWorkload.assigned_datacenter_code || "Pending"}{" "}
                  {viewingWorkload.assigned_grid_zone ? `(${viewingWorkload.assigned_grid_zone})` : ""}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Scheduled Window</span>
                <span className="text-slate-200 tabular-nums">
                  {formatIST(viewingWorkload.scheduled_start, settings.timezone)} →{" "}
                  {formatIST(viewingWorkload.scheduled_end, settings.timezone)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Hard Deadline</span>
                <span className="text-amber-300 tabular-nums">
                  {formatIST(viewingWorkload.deadline, settings.timezone)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Carbon Impact</span>
                <span className="font-bold text-emerald-400 tabular-nums">
                  {viewingWorkload.optimized_emissions_kg.toFixed(1)} kg CO2 (saved{" "}
                  {viewingWorkload.carbon_savings_kg.toFixed(1)} kg / {viewingWorkload.savings_pct.toFixed(1)}%)
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex flex-wrap gap-1.5">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleStatusChange(viewingWorkload, "running")}
                >
                  <Play className="h-3.5 w-3.5 text-cyan-400" /> Run
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleStatusChange(viewingWorkload, "completed")}
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Complete
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleStatusChange(viewingWorkload, "cancelled")}
                >
                  <XCircle className="h-3.5 w-3.5 text-rose-400" /> Cancel
                </Button>
              </div>
              <Link to="/scheduler">
                <Button size="sm">
                  <Sparkles className="h-3.5 w-3.5" /> Inspect AI Slots
                </Button>
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
