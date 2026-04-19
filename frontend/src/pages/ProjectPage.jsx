import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import {
  useProject,
  useProjectStats,
  useTasks,
  useCreateTask,
  useUpdateTask,
  useDeleteTask,
} from "../hooks/useTasks";
import { useAuth } from "../hooks/useAuth";

const STATUSES = ["todo", "in_progress", "in_review", "done"];
const STATUS_LABELS = {
  todo: "To Do",
  in_progress: "In Progress",
  in_review: "In Review",
  done: "Done",
};
const PRIORITIES = ["low", "medium", "high", "critical"];
const PRIORITY_COLORS = {
  low: "#6b7280",
  medium: "#3b82f6",
  high: "#f59e0b",
  critical: "#ef4444",
};

export default function ProjectPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { data: project } = useProject(id);
  const { data: stats } = useProjectStats(id);
  const { data: tasks, isLoading } = useTasks({ project: id });
  const createTask = useCreateTask();
  const updateTask = useUpdateTask();
  const deleteTask = useDeleteTask();

  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    title: "",
    description: "",
    priority: "medium",
    status: "todo",
    due_date: "",
  });

  const handleCreate = async (e) => {
    e.preventDefault();
    await createTask.mutateAsync({ ...form, project: Number(id) });
    setForm({ title: "", description: "", priority: "medium", status: "todo", due_date: "" });
    setShowForm(false);
  };

  const handleStatusChange = (taskId, newStatus) => {
    updateTask.mutate({ id: taskId, status: newStatus });
  };

  const tasksByStatus = (status) =>
    (tasks || []).filter((t) => t.status === status);

  return (
    <div className="page">
      <header className="topbar">
        <Link to="/" className="back-link">← Projects</Link>
        <span className="logo">{project?.name || "Loading…"}</span>
        <div />
      </header>

      <main className="content">
        {stats && (
          <div className="stats-bar">
            <span className="stat">Total: <strong>{stats.total}</strong></span>
            {STATUSES.map((s) => (
              <span key={s} className="stat">
                {STATUS_LABELS[s]}: <strong>{stats.by_status[s] || 0}</strong>
              </span>
            ))}
          </div>
        )}

        <div className="section-header">
          <h2>Tasks</h2>
          <button className="btn-primary" onClick={() => setShowForm(!showForm)}>
            {showForm ? "Cancel" : "+ Add Task"}
          </button>
        </div>

        {showForm && (
          <form className="inline-form task-form" onSubmit={handleCreate}>
            <input
              placeholder="Task title"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              required
            />
            <textarea
              placeholder="Description (optional)"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              rows={2}
            />
            <div className="form-row">
              <select
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>{p.charAt(0).toUpperCase() + p.slice(1)}</option>
                ))}
              </select>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                ))}
              </select>
              <input
                type="date"
                value={form.due_date}
                onChange={(e) => setForm({ ...form, due_date: e.target.value })}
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
                        <Link to={`/tasks/${task.id}`} className="task-title">
                          {task.title}
                        </Link>
                        <button
                          className="btn-danger-sm"
                          onClick={() => deleteTask.mutate(task.id)}
                        >
                          ×
                        </button>
                      </div>
                      <div className="task-meta">
                        <span
                          className="priority-badge"
                          style={{ color: PRIORITY_COLORS[task.priority] }}
                        >
                          ● {task.priority}
                        </span>
                        {task.due_date && (
                          <span className="due-date">Due {task.due_date}</span>
                        )}
                      </div>
                      {task.assignee && (
                        <div className="assignee">
                          👤 {task.assignee.username}
                        </div>
                      )}
                      <select
                        className="status-select"
                        value={task.status}
                        onChange={(e) => handleStatusChange(task.id, e.target.value)}
                      >
                        {STATUSES.map((s) => (
                          <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                  {tasksByStatus(status).length === 0 && (
                    <p className="empty-col">No tasks</p>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
