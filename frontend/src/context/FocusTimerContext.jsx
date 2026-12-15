import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { api } from "../services/api";

const FocusTimerContext = createContext(null);
export const TIMER_STORAGE_KEY = "focustrack_active_timer";

export const MODE_DEFAULTS = {
  focus: 25,
  short_break: 5,
  long_break: 15,
};

function readPersistedTimer() {
  try {
    const raw = window.localStorage.getItem(TIMER_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || (parsed.status !== "running" && parsed.status !== "paused")) {
      return null;
    }
    const plannedMinutes = Math.max(1, Math.min(240, Number(parsed.plannedMinutes) || 25));
    const accumulated = Math.max(0, Number(parsed.accumulatedSeconds) || 0);
    const extra =
      parsed.status === "running" && parsed.lastResumedAtMs
        ? Math.max(0, Math.floor((Date.now() - Number(parsed.lastResumedAtMs)) / 1000))
        : 0;
    const totalElapsed = accumulated + extra;
    const secondsLeft = Math.max(0, plannedMinutes * 60 - totalElapsed);
    return {
      mode: parsed.mode || "focus",
      plannedMinutes,
      secondsLeft,
      status: parsed.status,
      selectedTaskId: parsed.selectedTaskId || "",
      notes: parsed.notes || "",
      startedAt: parsed.startedAt || new Date().toISOString(),
      clientSessionId: parsed.clientSessionId || null,
      accumulatedSeconds: totalElapsed,
      lastResumedAtMs: parsed.status === "running" ? Date.now() : null,
      completedNotified: secondsLeft === 0,
    };
  } catch {
    return null;
  }
}

function writePersistedTimer(data) {
  try {
    if (!data || data.status === "idle") {
      window.localStorage.removeItem(TIMER_STORAGE_KEY);
    } else {
      window.localStorage.setItem(TIMER_STORAGE_KEY, JSON.stringify(data));
    }
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

export function FocusTimerProvider({ children, onNotify }) {
  const initialRef = useRef(undefined);
  if (initialRef.current === undefined) {
    initialRef.current = readPersistedTimer();
  }
  const initial = initialRef.current;

  const [mode, setMode] = useState(initial?.mode || "focus");
  const [plannedMinutes, setPlannedMinutes] = useState(initial?.plannedMinutes || 25);
  const [secondsLeft, setSecondsLeft] = useState(
    initial ? initial.secondsLeft : 25 * 60
  );
  const [status, setStatus] = useState(initial?.status || "idle"); // idle | running | paused
  const [selectedTaskId, setSelectedTaskIdState] = useState(initial?.selectedTaskId || "");
  const [notes, setNotesState] = useState(initial?.notes || "");
  const [lastCompleted, setLastCompleted] = useState(null);

  const startedAtRef = useRef(initial?.startedAt || null);
  const accumulatedRef = useRef(initial?.accumulatedSeconds || 0);
  const lastResumedAtRef = useRef(initial?.lastResumedAtMs || null);
  const elapsedRef = useRef(initial?.accumulatedSeconds || 0);
  const savingRef = useRef(false);
  const clientSessionIdRef = useRef(initial?.clientSessionId || null);
  const completedNotifiedRef = useRef(initial?.completedNotified || false);

  const persistSnapshot = (overrides = {}) => {
    const nextStatus = overrides.status ?? status;
    if (nextStatus === "idle") {
      writePersistedTimer(null);
      return;
    }
    writePersistedTimer({
      mode: overrides.mode ?? mode,
      plannedMinutes: overrides.plannedMinutes ?? plannedMinutes,
      status: nextStatus,
      selectedTaskId: overrides.selectedTaskId ?? selectedTaskId,
      notes: overrides.notes ?? notes,
      startedAt: overrides.startedAt ?? startedAtRef.current,
      clientSessionId: overrides.clientSessionId ?? clientSessionIdRef.current,
      accumulatedSeconds: overrides.accumulatedSeconds ?? accumulatedRef.current,
      lastResumedAtMs:
        overrides.lastResumedAtMs !== undefined
          ? overrides.lastResumedAtMs
          : lastResumedAtRef.current,
    });
  };

  const setSelectedTaskId = (val) => {
    setSelectedTaskIdState(val);
    if (status !== "idle") {
      persistSnapshot({ selectedTaskId: val });
    }
  };

  const setNotes = (val) => {
    setNotesState(val);
    if (status !== "idle") {
      persistSnapshot({ notes: val });
    }
  };

  useEffect(() => {
    if (status !== "running") return undefined;
    if (!lastResumedAtRef.current) {
      lastResumedAtRef.current = Date.now();
    }
    const id = setInterval(() => {
      const sinceResume = Math.max(
        0,
        Math.floor((Date.now() - lastResumedAtRef.current) / 1000)
      );
      const totalElapsed = accumulatedRef.current + sinceResume;
      elapsedRef.current = totalElapsed;
      const remaining = Math.max(0, plannedMinutes * 60 - totalElapsed);
      setSecondsLeft(remaining);
      if (remaining === 0 && !completedNotifiedRef.current) {
        completedNotifiedRef.current = true;
        onNotify?.(`${mode.replace("_", " ")} timer complete! Click End & Save to record.`);
      }
    }, 1000);
    return () => clearInterval(id);
  }, [status, mode, plannedMinutes, onNotify]);

  const selectMode = (newMode, customMins) => {
    if (status !== "idle") return;
    const mins = customMins ?? MODE_DEFAULTS[newMode] ?? 25;
    setMode(newMode);
    setPlannedMinutes(mins);
    setSecondsLeft(mins * 60);
  };

  const setCustomDuration = (mins) => {
    const clamped = Math.max(1, Math.min(240, Number(mins) || 25));
    setPlannedMinutes(clamped);
    if (status === "idle") {
      setSecondsLeft(clamped * 60);
    }
  };

  const start = (overrideMode, overrideMinutes) => {
    if (status === "running") return;
    const activeMode = overrideMode || mode;
    const activeMins = overrideMinutes || plannedMinutes;
    const nowMs = Date.now();
    if (status === "idle") {
      const startedIso = new Date(nowMs).toISOString();
      const cid = `sess_${nowMs}_${Math.random().toString(36).slice(2, 8)}`;
      if (overrideMode) setMode(overrideMode);
      if (overrideMinutes) setPlannedMinutes(overrideMinutes);
      startedAtRef.current = startedIso;
      accumulatedRef.current = 0;
      lastResumedAtRef.current = nowMs;
      elapsedRef.current = 0;
      completedNotifiedRef.current = false;
      clientSessionIdRef.current = cid;
      setSecondsLeft(activeMins * 60);
      setLastCompleted(null);
      setStatus("running");
      persistSnapshot({
        mode: activeMode,
        plannedMinutes: activeMins,
        status: "running",
        startedAt: startedIso,
        clientSessionId: cid,
        accumulatedSeconds: 0,
        lastResumedAtMs: nowMs,
      });
    } else {
      lastResumedAtRef.current = nowMs;
      setStatus("running");
      persistSnapshot({ status: "running", lastResumedAtMs: nowMs });
    }
  };

  const pause = () => {
    if (status !== "running") return;
    const sinceResume = lastResumedAtRef.current
      ? Math.max(0, Math.floor((Date.now() - lastResumedAtRef.current) / 1000))
      : 0;
    const totalElapsed = accumulatedRef.current + sinceResume;
    accumulatedRef.current = totalElapsed;
    elapsedRef.current = totalElapsed;
    lastResumedAtRef.current = null;
    setSecondsLeft(Math.max(0, plannedMinutes * 60 - totalElapsed));
    setStatus("paused");
    persistSnapshot({
      status: "paused",
      accumulatedSeconds: totalElapsed,
      lastResumedAtMs: null,
    });
  };

  const resume = () => {
    if (status !== "paused") return;
    const nowMs = Date.now();
    lastResumedAtRef.current = nowMs;
    setStatus("running");
    persistSnapshot({ status: "running", lastResumedAtMs: nowMs });
  };

  const endSession = async () => {
    if (status === "idle" || savingRef.current) return null;
    savingRef.current = true;
    const sinceResume =
      status === "running" && lastResumedAtRef.current
        ? Math.max(0, Math.floor((Date.now() - lastResumedAtRef.current) / 1000))
        : 0;
    const actualSeconds = Math.max(1, accumulatedRef.current + sinceResume);
    const startTime = startedAtRef.current || new Date(Date.now() - actualSeconds * 1000).toISOString();
    const endTime = new Date().toISOString();
    const cid = clientSessionIdRef.current;

    setStatus("idle");
    setSecondsLeft(plannedMinutes * 60);
    startedAtRef.current = null;
    accumulatedRef.current = 0;
    lastResumedAtRef.current = null;
    elapsedRef.current = 0;
    clientSessionIdRef.current = null;
    writePersistedTimer(null);

    try {
      const saved = await api.saveFocusSession({
        task_id: selectedTaskId ? Number(selectedTaskId) : null,
        mode,
        planned_minutes: plannedMinutes,
        actual_seconds: actualSeconds,
        start_time: startTime,
        end_time: endTime,
        notes,
        client_session_id: cid,
      });
      setLastCompleted(saved);
      setNotes("");
      onNotify?.(`Saved ${Math.round(actualSeconds / 60)}m ${mode.replace("_", " ")} session.`);
      return saved;
    } catch (err) {
      onNotify?.(err.message || "Failed to save focus session.", "error");
      return null;
    } finally {
      savingRef.current = false;
    }
  };

  return (
    <FocusTimerContext.Provider
      value={{
        mode,
        plannedMinutes,
        secondsLeft,
        status,
        selectedTaskId,
        setSelectedTaskId,
        notes,
        setNotes,
        lastCompleted,
        setLastCompleted,
        selectMode,
        setCustomDuration,
        start,
        pause,
        resume,
        endSession,
      }}
    >
      {children}
    </FocusTimerContext.Provider>
  );
}

export function useFocusTimer() {
  return useContext(FocusTimerContext);
}
