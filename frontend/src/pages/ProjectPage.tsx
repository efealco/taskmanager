import { useState, type SyntheticEvent } from "react";
import { Link, useParams } from "react-router-dom";
import AiBreakdownDialog from "../components/AiBreakdownDialog";
import AiFeatureGate from "../components/AiFeatureGate";
import SummaryPanel from "../components/SummaryPanel";
import TriagePanel from "../components/TriagePanel";
import type { TaskPriority, TaskStatus } from "../api/types";
import { useProject, useProjectStats, useCreateTask, useDeleteTask, useTasks, useUpdateTask } from "../hooks/useTasks";

const STATUSES: TaskStatus[] = ["todo", "in_progress", "in_review", "done"];
const STATUS_LABELS: Record<TaskStatus, string> = {
  todo: "To Do",
  in_progress: "In Progress",
  in_review: "In Review",
  done: "Done",
};
const PRIORITIES: TaskPriority[] = ["low", "medium", "high", "critical"];
const PRIORITY_COLORS: Record<TaskPriority, string> = {
  low: "#6b7280",
  medium: "#3b82f6",
  high: "#f59e0b",
  critical: "#ef4444",
};

const EMPTY_FORM = {
  title: "",
  description: "",
  priority: "medium" as TaskPriority,
  status: "todo" as TaskStatus,
  due_date: "",
};

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = Number(id);
  const { data: project } = useProject(id);
  const { data: stats } = useProjectStats(id);
  const { data: tasks, isLoading } = useTasks({ project: id });
  const createTask = useCreateTask();
  const updateTask = useUpdateTask();
  const deleteTask = useDeleteTask();

  const [showForm, setShowForm] = useState(false);
  const [showBreakdown, setShowBreakdown] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);

  const handleCreate = async (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    await createTask.mutateAsync({
      ...form,
      project: projectId,
      due_date: form.due_date || null,
    });
    setForm(EMPTY_FORM);
    setShowForm(false);
  };

  const tasksByStatus = (status: TaskStatus) => (tasks ?? []).filter((t) => t.status === status);

  return (
    <div className="page">
      <header className="topbar">
        <Link to="/" className="back-link">← Projects</Link>
        <span className="logo">{project?.name ?? "Loading…"}</span>
        <div />
      </header>

      <main className="content">
        {stats && (
          <div className="stats-bar">
            <span className="stat">Total: <strong>{stats.total}</strong></span>
            {STATUSES.map((s) => (
              <span key={s} className="stat">
                {STATUS_LABELS[s]}: <strong>{stats.by_status[s]}</strong>
              </span>
            ))}
          </div>
        )}

        <AiFeatureGate>
          <div className="ai-grid">
            <SummaryPanel projectId={projectId} />
            <TriagePanel projectId={projectId} />
          </div>
        </AiFeatureGate>

        <div className="section-header">
          <h2>Tasks</h2>
          <div className="button-row">
            <AiFeatureGate>
              <button className="btn-ghost" onClick={() => { setShowBreakdown(true); }}>✨ Generate tasks</button>
            </AiFeatureGate>
            <button className="btn-primary" onClick={() => { setShowForm(!showForm); }}>
              {showForm ? "Cancel" : "+ Add Task"}
            </button>
          </div>
        </div>

        {showBreakdown && <AiBreakdownDialog projectId={projectId} onClose={() => { setShowBreakdown(false); }} />}

        {showForm && (
          <form className="inline-form task-form" onSubmit={(e) => void handleCreate(e)}>
            <input
              placeholder="Task title"
              aria-label="Task title"
              value={form.title}
              onChange={(e) => { setForm({ ...form, title: e.target.value }); }}
              required
            />
            <textarea
              placeholder="Description (optional)"
              aria-label="Task description"
              value={form.description}
              onChange={(e) => { setForm({ ...form, description: e.target.value }); }}
              rows={2}
            />
            <div className="form-row">
              <select
                aria-label="Priority"
                value={form.priority}
                onChange={(e) => { setForm({ ...form, priority: e.target.value as TaskPriority }); }}
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>{p.charAt(0).toUpperCase() + p.slice(1)}</option>
                ))}
              </select>
              <select
                aria-label="Status"
                value={form.status}
                onChange={(e) => { setForm({ ...form, status: e.target.value as TaskStatus }); }}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                ))}
              </select>
              <input
                type="date"
                aria-label="Due date"
                value={form.due_date}
                onChange={(e) => { setForm({ ...form, due_date: e.target.value }); }}
              />
            </div>
            <button type="submit" className="btn-primary" disabled={createTask.isPending}>
              {createTask.isPending ? "Adding…" : "Add Task"}
            </button>
          </form>
        )}

        {isLoading ? (
          <p className="loading">Loading tasks…</p>
        ) : (
          <div className="kanban-board">
            {STATUSES.map((status) => (
              <div key={status} className="kanban-col">
                <div className="kanban-col-header">
                  {STATUS_LABELS[status]}
                  <span className="count">{tasksByStatus(status).length}</span>
                </div>
                <div className="kanban-cards">
                  {tasksByStatus(status).map((task) => (
                    <div key={task.id} className="task-card">
                      <div className="task-card-top">
                        <Link to={`/tasks/${task.id}`} className="task-title">{task.title}</Link>
                        <button className="btn-danger-sm" onClick={() => { deleteTask.mutate(task.id); }} aria-label="Delete task">
                          ×
                        </button>
                      </div>
                      <div className="task-meta">
                        <span className="priority-badge" style={{ color: PRIORITY_COLORS[task.priority] }}>
                          ● {task.priority}
                        </span>
                        {task.due_date && <span className="due-date">Due {task.due_date}</span>}
                      </div>
                      {task.assignee && <div className="assignee">👤 {task.assignee.username}</div>}
                      <select
                        className="status-select"
                        aria-label={`Status of ${task.title}`}
                        value={task.status}
                        onChange={(e) => { updateTask.mutate({ id: task.id, status: e.target.value as TaskStatus }); }}
                      >
                        {STATUSES.map((s) => (
                          <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                  {tasksByStatus(status).length === 0 && <p className="empty-col">No tasks</p>}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
