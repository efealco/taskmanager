import { useState, type SyntheticEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type { TaskStatus } from "../api/types";
import { useComments, useCreateComment, useTask, useUpdateTask } from "../hooks/useTasks";

const STATUS_LABELS: Record<TaskStatus, string> = {
  todo: "To Do",
  in_progress: "In Progress",
  in_review: "In Review",
  done: "Done",
};

export default function TaskPage() {
  const { id } = useParams<{ id: string }>();
  const taskId = Number(id);
  const { data: task, isLoading } = useTask(id);
  const updateTask = useUpdateTask();
  const { data: comments } = useComments(id);
  const createComment = useCreateComment(taskId);
  const [commentBody, setCommentBody] = useState("");

  const handleComment = async (e: SyntheticEvent<HTMLFormElement>) => {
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
        <Link to={`/projects/${task.project}`} className="back-link">← {task.project_name}</Link>
        <span className="logo">Task Detail</span>
        <div />
      </header>

      <main className="content task-detail">
        <div className="task-detail-header">
          <h2>{task.title}</h2>
          <select
            className="status-select"
            aria-label="Task status"
            value={task.status}
            onChange={(e) => { updateTask.mutate({ id: taskId, status: e.target.value as TaskStatus }); }}
          >
            {(Object.keys(STATUS_LABELS) as TaskStatus[]).map((value) => (
              <option key={value} value={value}>{STATUS_LABELS[value]}</option>
            ))}
          </select>
        </div>

        {task.description && <p className="task-description">{task.description}</p>}

        <div className="task-info-grid">
          <div className="info-item">
            <span className="info-label">Priority</span>
            <span className="info-value">{task.priority}</span>
          </div>
          <div className="info-item">
            <span className="info-label">Assignee</span>
            <span className="info-value">{task.assignee ? task.assignee.username : "Unassigned"}</span>
          </div>
          <div className="info-item">
            <span className="info-label">Due date</span>
            <span className="info-value">{task.due_date ?? "—"}</span>
          </div>
          <div className="info-item">
            <span className="info-label">Created by</span>
            <span className="info-value">{task.created_by.username}</span>
          </div>
        </div>

        <section className="comments-section">
          <h3>Comments ({comments?.length ?? 0})</h3>
          <div className="comments-list">
            {comments?.length === 0 && <p className="empty-state">No comments yet.</p>}
            {comments?.map((c) => (
              <div key={c.id} className="comment">
                <div className="comment-header">
                  <strong>{c.author.username}</strong>
                  <span className="comment-time">{new Date(c.created_at).toLocaleString()}</span>
                </div>
                <p className="comment-body">{c.body}</p>
              </div>
            ))}
          </div>
          <form className="comment-form" onSubmit={(e) => void handleComment(e)}>
            <textarea
              placeholder="Add a comment…"
              aria-label="Comment"
              value={commentBody}
              onChange={(e) => { setCommentBody(e.target.value); }}
              rows={3}
              required
            />
            <button type="submit" className="btn-primary" disabled={createComment.isPending}>
              {createComment.isPending ? "Posting…" : "Post comment"}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
