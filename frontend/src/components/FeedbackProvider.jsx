import { useCallback, useEffect, useMemo, useState } from "react";
import { FeedbackContext } from "../feedback";
import { Button, IssueList, Modal } from "./ui";

const TOAST_STYLES = {
  success: "bg-ink text-white",
  warning: "bg-warn-soft text-warn-ink border border-warn-line",
  error: "bg-bad-soft text-bad-ink border border-bad-line",
};

const Toast = ({ toast, onClose }) => {
  useEffect(() => {
    if (toast.tone !== "success") return undefined; // problems stay until they are closed
    const timer = setTimeout(onClose, 5000);
    return () => clearTimeout(timer);
  }, [toast, onClose]);

  return (
    <div className="fixed z-40 bottom-20 md:bottom-4 inset-x-4 flex justify-center pointer-events-none">
      <div role={toast.tone === "success" ? "status" : "alert"} className={`pointer-events-auto max-w-lg rounded-lg shadow-lg px-4 py-3 flex items-start gap-4 ${TOAST_STYLES[toast.tone]}`}>
        <p>{toast.text}</p>
        <button type="button" aria-label="Close message" onClick={onClose}>✕</button>
      </div>
    </div>
  );
};

// Blocks double clicks straight away, but only shows itself if things take a while
const Progress = () => (
  <div className="fixed inset-0 z-30 cursor-wait">
    <div role="progressbar" aria-label="Loading" className="h-1 bg-brand-light animate-progress" />
    <p className="animate-appear-late mx-auto mt-4 w-fit rounded-lg bg-ink text-white px-4 py-2 shadow-lg">Working on it...</p>
  </div>
);

export default function FeedbackProvider({ children }) {
  const [busy, setBusy] = useState(0);
  const [toast, setToast] = useState(null); // { text, tone }
  const [refused, setRefused] = useState(null); // { issues, retry }
  const [question, setQuestion] = useState(null); // { title, text, action, danger, answer }

  const run = useCallback(async (action, { success, warning, done } = {}) => {
    const attempt = async (force) => {
      setBusy((n) => n + 1);
      try {
        const result = await action(force);
        const caution = warning?.(result);
        if (caution) setToast({ text: caution, tone: "warning" });
        else if (success) setToast({ text: success, tone: "success" });
        done?.(result);
      } catch (error) {
        if (error.issues && !force) setRefused({ issues: error.issues, retry: () => attempt(true) });
        else setToast({ text: error.message, tone: "error" });
      } finally {
        setBusy((n) => n - 1);
      }
    };
    await attempt(false);
  }, []);

  const confirm = useCallback((details) => new Promise((resolve) => {
    setQuestion({ ...details, answer: (value) => { setQuestion(null); resolve(value); } });
  }), []);

  const closeToast = useCallback(() => setToast(null), []);
  const value = useMemo(() => ({ run, confirm }), [run, confirm]);

  return (
    <FeedbackContext.Provider value={value}>
      {children}
      {question && (
        <Modal
          title={question.title}
          onClose={() => question.answer(false)}
          actions={
            <>
              <Button variant="light" onClick={() => question.answer(false)}>Go back</Button>
              <Button variant={question.danger ? "danger" : "primary"} onClick={() => question.answer(true)}>{question.action}</Button>
            </>
          }
        >
          <p className="text-muted">{question.text}</p>
        </Modal>
      )}
      {refused && (
        <Modal
          title="This breaks some rules"
          onClose={() => setRefused(null)}
          actions={
            <>
              <Button variant="light" onClick={() => setRefused(null)}>Go back</Button>
              <Button variant="danger" onClick={() => { setRefused(null); refused.retry(); }}>Continue anyway</Button>
            </>
          }
        >
          <IssueList issues={refused.issues} />
        </Modal>
      )}
      {toast && <Toast toast={toast} onClose={closeToast} />}
      {busy > 0 && <Progress />}
    </FeedbackContext.Provider>
  );
}
