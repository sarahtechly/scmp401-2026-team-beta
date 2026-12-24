import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';

/** Accessible confirmation / input modal built on the native <dialog>: focus trap, Esc to cancel, focus returns to the opener. */
const Ctx = createContext(async () => null);
export const useDialog = () => useContext(Ctx);

function Modal({ title, message, fields = [], confirmLabel = 'Confirm', danger, onClose }) {
  const ref = useRef();
  const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.name, f.value ?? ''])));
  useEffect(() => { ref.current.showModal(); }, []);
  return (
    <dialog ref={ref} className="modal" aria-labelledby="dlg-title" aria-describedby={message ? 'dlg-msg' : undefined}
      onCancel={(e) => { e.preventDefault(); onClose(null); }}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); onClose(values); }}>
        <h3 id="dlg-title">{title}</h3>
        {message && <p id="dlg-msg">{message}</p>}
        {fields.map((f, i) => (
          <label key={f.name}>{f.label}
            <input {...f.input} autoFocus={i === 0} required value={values[f.name]} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
          </label>))}
        <div className="modal-actions">
          {/* without fields, Cancel gets focus first so Enter never confirms by accident */}
          <button type="button" className="btn ghost" autoFocus={!fields.length} onClick={() => onClose(null)}>Cancel</button>
          <button className={'btn' + (danger ? ' danger' : '')}>{confirmLabel}</button>
        </div>
      </form>
    </dialog>);
}

export function DialogProvider({ children }) {
  const [req, setReq] = useState(null);
  const ask = useCallback((options) => new Promise((resolve) => {
    const opener = document.activeElement;
    setReq({ ...options, resolve: (v) => { setReq(null); resolve(v); requestAnimationFrame(() => opener?.focus?.()); } });
  }), []);
  return <Ctx.Provider value={ask}>{children}{req && <Modal {...req} onClose={req.resolve} />}</Ctx.Provider>;
}

/** Persistent page-level error with a retry action (toasts disappear, this does not). */
export const ErrorBanner = ({ message, onRetry }) => message ? (
  <div className="banner" role="alert"><span><b aria-hidden="true">⚠ </b>{message}</span>
    {onRetry && <button type="button" className="btn ghost sm" onClick={onRetry}>Try again</button>}</div>) : null;
