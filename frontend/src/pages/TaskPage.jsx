import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useTask, useUpdateTask, useComments, useCreateComment } from "../hooks/useTasks";

const STATUS_LABELS = {
  todo: "To Do",
  in_progress: "In Progress",
  in_review: "In Review",
  done: "Done",
};

export default function TaskPage() {
  const { id } = useParams();
  const { data: task, isLoading } = useTask(id);
  const updateTask = useUpdateTask();
  const { data: comments } = useComments(id);
  const createComment = useCreateComment(Number(id));
  const [commentBody, setCommentBody] = useState("");

  const handleStatusChange = (e) => {
    updateTask.mutate({ id: Number(id), status: e.target.value });
  };

  const handleComment = async (e) => {
    e.preventDefault();
    if (!commentBody.trim()) return;
    await createComment.mutateAsync({ body: commentBody });
    setCommentBody("");
  };

  if (isLoading) return <div className="page"><p className="loading">Loading…</p></div>;
  if (!task) return <div className="page"><p>Task not found.</p></div>;

  return (
    <div className="page">
      <header className="topbar">
        <Link to={`/projects/${task.project}`} className="back-link">
          ← {task.project_name}
        </Link>
        <span className="logo">Task Detail</span>
        <div />
      </header>

      <main className="content task-detail">
        <div className="task-detail-header">
          <h2>{task.title}</h2>
          <select
            className="status-select"
            value={task.status}
            onChange={handleStatusChange}
          >
            {Object.entries(STATUS_LABELS).map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </select>
        </div>

        {task.description && (
          <p className="task-description">{task.description}</p>
        )}

        <div className="task-info-grid">
          <div className="info-item">
            <span className="info-label">Priority</span>
            <span className="info-value">{task.priority}</span>
          </div>
          <div className="info-item">
            <span className="info-label">Assignee</span>
            <span className="info-value">
              {task.assignee ? task.assignee.username : "Unassigned"}
            </span>
          </div>
          <div className="info-item">
            <span className="info-label">Due date</span>
            <span className="info-value">{task.due_date || "—"}</span>
          </div>
          <div className="info-item">
            <span className="info-label">Created by</span>
            <span className="info-value">{task.created_by?.username}</span>
          </div>
        </div>

        <section className="comments-section">
          <h3>Comments ({comments?.length || 0})</h3>
          <div className="comments-list">
            {comments?.length === 0 && (
              <p className="empty-state">No comments yet.</p>
            )}
            {comments?.map((c) => (
              <div key={c.id} className="comment">
                <div className="comment-header">
                  <strong>{c.author.username}</strong>
                  <span className="comment-time">
                    {new Date(c.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="comment-body">{c.body}</p>
              </div>
            ))}
          </div>
          <form className="comment-form" onSubmit={handleComment}>
            <textarea
              placeholder="Add a comment…"
              value={commentBody}
              onChange={(e) => setCommentBody(e.target.value)}
              rows={3}
              required
            />
            <button
              type="submit"
              className="btn-primary"
              disabled={createComment.isPending}
            >
              {createComment.isPending ? "Posting…" : "Post comment"}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
