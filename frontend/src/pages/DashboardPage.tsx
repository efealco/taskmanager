import { useState, type SyntheticEvent } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { useCreateProject, useDeleteProject, useProjects } from "../hooks/useTasks";

export default function DashboardPage() {
  const { user, logout } = useAuth();
  const { data: projects, isLoading } = useProjects();
  const createProject = useCreateProject();
  const deleteProject = useDeleteProject();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ name: "", description: "" });

  const handleCreate = async (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    await createProject.mutateAsync(form);
    setForm({ name: "", description: "" });
    setShowForm(false);
  };

  return (
    <div className="page">
      <header className="topbar">
        <span className="logo">TaskManager</span>
        <div className="topbar-right">
          <span className="user-email">{user?.email}</span>
          <button className="btn-ghost" onClick={logout}>Sign out</button>
        </div>
      </header>

      <main className="content">
        <div className="section-header">
          <h2>Projects</h2>
          <button className="btn-primary" onClick={() => { setShowForm(!showForm); }}>
            {showForm ? "Cancel" : "+ New Project"}
          </button>
        </div>

        {showForm && (
          <form className="inline-form" onSubmit={(e) => void handleCreate(e)}>
            <input
              placeholder="Project name"
              aria-label="Project name"
              value={form.name}
              onChange={(e) => { setForm({ ...form, name: e.target.value }); }}
              required
            />
            <input
              placeholder="Description (optional)"
              aria-label="Project description"
              value={form.description}
              onChange={(e) => { setForm({ ...form, description: e.target.value }); }}
            />
            <button type="submit" className="btn-primary" disabled={createProject.isPending}>
              {createProject.isPending ? "Creating…" : "Create"}
            </button>
          </form>
        )}

        {isLoading ? (
          <p className="loading">Loading projects…</p>
        ) : projects?.length === 0 ? (
          <div className="empty-state">
            <p>No projects yet. Create one to get started.</p>
          </div>
        ) : (
          <div className="card-grid">
            {projects?.map((project) => (
              <div key={project.id} className="project-card">
                <div className="project-card-header">
                  <Link to={`/projects/${project.id}`} className="project-name">
                    {project.name}
                  </Link>
                  <button className="btn-danger-sm" onClick={() => { deleteProject.mutate(project.id); }}>
                    Delete
                  </button>
                </div>
                {project.description && <p className="project-desc">{project.description}</p>}
                <div className="project-meta">
                  <span>{project.task_count} task{project.task_count === 1 ? "" : "s"}</span>
                  <span>{project.members.length} member{project.members.length === 1 ? "" : "s"}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
