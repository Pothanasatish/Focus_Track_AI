import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, Edit3, Plus, Trash2 } from "lucide-react";
import { api } from "../services/api";

const PRIORITY_BADGE = {
  high: "badge-err",
  medium: "badge-warn",
  low: "badge-ok",
};

export function StudyPlannerPage({ onNotify }) {
  const { t } = useTranslation();
  const [tasks, setTasks] = useState([]);
  const [view, setView] = useState("kanban"); // list | kanban | calendar
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const [editingId, setEditingId] = useState(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [status, setStatus] = useState("todo");
  const [dueDate, setDueDate] = useState(new Date().toISOString().slice(0, 10));
  const [estMins, setEstMins] = useState(30);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listTasks({
        status: statusFilter,
        priority: priorityFilter,
      });
      setTasks(data || []);
    } catch (err) {
      onNotify?.(err.message || "Failed to load study tasks.", "error");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, onNotify]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const resetForm = () => {
    setEditingId(null);
    setTitle("");
    setDescription("");
    setPriority("medium");
    setStatus("todo");
    setDueDate(new Date().toISOString().slice(0, 10));
    setEstMins(30);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!title.trim()) {
      onNotify?.("Task title is required.", "error");
      return;
    }
    const payload = {
      title: title.trim(),
      description: description.trim(),
      priority,
      status,
      due_date: dueDate || null,
      estimated_minutes: Number(estMins) || 25,
    };
    try {
      if (editingId) {
        await api.updateTask(editingId, payload);
        onNotify?.(t("planner.taskUpdated"));
      } else {
        await api.createTask(payload);
        onNotify?.(t("planner.taskCreated"));
      }
      resetForm();
      loadTasks();
    } catch (err) {
      onNotify?.(err.message || "Could not save task.", "error");
    }
  };

  const handleEdit = (t) => {
    setEditingId(t.id);
    setTitle(t.title);
    setDescription(t.description || "");
    setPriority(t.priority);
    setStatus(t.status);
    setDueDate(t.due_date || "");
    setEstMins(t.estimated_minutes || 25);
  };

  const handleStatusChange = async (task, nextStatus) => {
    try {
      await api.updateTask(task.id, { status: nextStatus });
      if (nextStatus === "completed") {
        onNotify?.(t("planner.taskCompleted", { title: task.title }));
      }
      loadTasks();
    } catch (err) {
      onNotify?.(err.message || "Failed to update task status.", "error");
    }
  };

  const handleDelete = async (taskId) => {
    try {
      await api.deleteTask(taskId);
      onNotify?.(t("planner.taskDeleted"));
      loadTasks();
    } catch (err) {
      onNotify?.(err.message || "Failed to delete task.", "error");
    }
  };

  const completedCount = tasks.filter((t) => t.status === "completed").length;
  const pct = tasks.length > 0 ? Math.round((completedCount / tasks.length) * 100) : 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Header & Progress */}
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>{t("planner.title")}</h2>
          <span className="muted" style={{ fontSize: "0.86rem" }}>
            {t("planner.completedCount", { done: completedCount, total: tasks.length, pct })}
          </span>
          <div style={{ width: 220, maxWidth: "100%", height: 6, background: "var(--border)", borderRadius: 99, marginTop: 8 }}>
            <div style={{ width: `${pct}%`, height: "100%", background: "var(--primary)", borderRadius: 99 }} />
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <select className="select" style={{ width: 135 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">{t("planner.allStatus")}</option>
            <option value="todo">{t("planner.todo")}</option>
            <option value="in_progress">{t("planner.inProgress")}</option>
            <option value="completed">{t("planner.completed")}</option>
          </select>
          <select className="select" style={{ width: 135 }} value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
            <option value="">{t("planner.allPriority")}</option>
            <option value="high">{t("planner.high")}</option>
            <option value="medium">{t("planner.medium")}</option>
            <option value="low">{t("planner.low")}</option>
          </select>
          {["list", "kanban", "calendar"].map((v) => (
            <button
              key={v}
              type="button"
              className={`btn ${view === v ? "btn-primary" : ""}`}
              style={{ textTransform: "capitalize" }}
              onClick={() => setView(v)}
            >
              {t(`planner.${v}`)}
            </button>
          ))}
        </div>
      </div>

      {/* Create / Edit Task Form */}
      <form className="card" onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div className="grid-4">
          <input
            className="input"
            placeholder={t("planner.taskTitlePlaceholder")}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <select className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="low">{t("planner.lowPriority")}</option>
            <option value="medium">{t("planner.mediumPriority")}</option>
            <option value="high">{t("planner.highPriority")}</option>
          </select>
          <input className="input" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
          <div style={{ display: "flex", gap: 8 }}>
            <input
              className="input"
              type="number"
              min="5"
              max="480"
              value={estMins}
              onChange={(e) => setEstMins(e.target.value)}
              title="Estimated minutes"
            />
            <button type="submit" className="btn btn-primary" style={{ whiteSpace: "nowrap" }}>
              <Plus size={15} /> {editingId ? t("planner.updateTask") : t("planner.addTask")}
            </button>
            {editingId && (
              <button type="button" className="btn" onClick={resetForm}>
                {t("common.cancel")}
              </button>
            )}
          </div>
        </div>
        <input
          className="input"
          placeholder={t("planner.descPlaceholder")}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </form>

      {/* Views */}
      {loading ? (
        <div className="skeleton" />
      ) : tasks.length === 0 ? (
        <div className="card muted">
          {t("planner.noTasks")}
        </div>
      ) : view === "list" ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {tasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              onEdit={handleEdit}
              onDelete={handleDelete}
              onStatusChange={handleStatusChange}
              t={t}
            />
          ))}
        </div>
      ) : view === "kanban" ? (
        <div className="grid-3">
          {[
            { key: "todo", label: t("planner.todo") },
            { key: "in_progress", label: t("planner.inProgress") },
            { key: "completed", label: t("planner.completed") },
          ].map((col) => {
            const colTasks = tasks.filter((task) => task.status === col.key);
            return (
              <div key={col.key} className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{col.label}</strong>
                  <span className="badge">{colTasks.length}</span>
                </div>
                {colTasks.length === 0 ? (
                  <span className="muted" style={{ fontSize: "0.82rem" }}>{t("planner.emptyColumn")}</span>
                ) : (
                  colTasks.map((task) => (
                    <TaskCard
                      key={task.id}
                      task={task}
                      onEdit={handleEdit}
                      onDelete={handleDelete}
                      onStatusChange={handleStatusChange}
                      t={t}
                    />
                  ))
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t("planner.calendarTitle")}</h3>
          <div className="grid-3">
            {Object.entries(
              tasks.reduce((acc, task) => {
                const key = task.due_date || t("planner.unscheduled");
                acc[key] = acc[key] || [];
                acc[key].push(task);
                return acc;
              }, {})
            ).map(([dateKey, items]) => (
              <div key={dateKey} className="card" style={{ background: "var(--bg)" }}>
                <strong style={{ color: "var(--secondary)" }}>{dateKey}</strong>
                <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
                  {items.map((task) => (
                    <div key={task.id} style={{ fontSize: "0.84rem", display: "flex", justifyContent: "space-between" }}>
                      <span style={{ textDecoration: task.status === "completed" ? "line-through" : "none" }}>
                        {task.title}
                      </span>
                      <span className="muted">{task.estimated_minutes}m</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function TaskCard({ task, onEdit, onDelete, onStatusChange, t }) {
  return (
    <div className="card" style={{ background: "var(--bg)", padding: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
        <div>
          <strong
            style={{
              textDecoration: task.status === "completed" ? "line-through" : "none",
              color: task.status === "completed" ? "var(--muted)" : "var(--text)",
            }}
          >
            {task.title}
          </strong>
          {task.description && (
            <div className="muted" style={{ fontSize: "0.8rem", marginTop: 4 }}>
              {task.description}
            </div>
          )}
        </div>
        <span className={`badge ${PRIORITY_BADGE[task.priority] || ""}`}>{t(`planner.${task.priority}`)}</span>
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 12, gap: 6, flexWrap: "wrap" }}>
        <span className="muted" style={{ fontSize: "0.76rem" }}>
          {task.due_date || t("planner.noDueDate")} • {task.estimated_minutes}m
        </span>
        <div style={{ display: "flex", gap: 6 }}>
          {task.status !== "in_progress" && task.status !== "completed" && (
            <button type="button" className="btn" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => onStatusChange(task, "in_progress")}>
              {t("planner.startBtn")}
            </button>
          )}
          {task.status !== "completed" && (
            <button type="button" className="btn btn-primary" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => onStatusChange(task, "completed")} title={t("planner.doneBtn")}>
              <CheckCircle2 size={13} /> {t("planner.doneBtn")}
            </button>
          )}
          <button type="button" className="btn" style={{ padding: "4px 8px" }} onClick={() => onEdit(task)} aria-label="Edit task">
            <Edit3 size={13} />
          </button>
          <button type="button" className="btn btn-danger" style={{ padding: "4px 8px" }} onClick={() => onDelete(task.id)} aria-label="Delete task">
            <Trash2 size={13} />
          </button>
        </div>
      </div>
    </div>
  );
}
