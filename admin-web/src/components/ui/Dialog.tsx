import { X } from 'lucide-react';
import { useEffect, useRef, type FormEvent, type ReactNode } from 'react';

import { errorMessage } from '@/api/apiError';

import { Button } from './Button';
import { Spinner } from './States';

/**
 * A modal dialog (native <dialog>: focus is trapped and Escape closes it). Used to confirm every
 * decision that is sent to the server, so nothing is recorded with a single click.
 */
export function Dialog({
  open,
  title,
  description,
  onClose,
  onSubmit,
  submitLabel,
  submitTone = 'primary',
  submitDisabled = false,
  pending = false,
  error,
  children,
}: {
  open: boolean;
  title: string;
  description?: ReactNode;
  onClose: () => void;
  onSubmit: () => void;
  submitLabel: string;
  submitTone?: 'primary' | 'danger';
  submitDisabled?: boolean;
  pending?: boolean;
  error?: unknown;
  children?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!pending && !submitDisabled) onSubmit();
  };

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(event) => {
        if (pending) event.preventDefault();
      }}
      aria-labelledby="dialog-title"
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-lg border border-slate-200 bg-white p-0 text-slate-900 shadow-xl backdrop:bg-slate-950/40"
    >
      {open ? (
        <form onSubmit={submit}>
          <header className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div>
              <h2 id="dialog-title" className="text-base font-semibold">
                {title}
              </h2>
              {description ? <div className="mt-1 text-sm text-slate-600">{description}</div> : null}
            </div>
            <button type="button" onClick={onClose} disabled={pending} className="rounded-md p-1 text-slate-500 hover:bg-slate-100" aria-label="Close">
              <X className="size-4" />
            </button>
          </header>
          {children ? <div className="space-y-4 px-5 py-4">{children}</div> : null}
          {error ? (
            <p role="alert" className="mx-5 mb-2 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
              {errorMessage(error)}
            </p>
          ) : null}
          <footer className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3">
            <Button onClick={onClose} disabled={pending}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={submitDisabled || pending}
              className={submitTone === 'danger' ? '!bg-red-700 hover:!bg-red-800 disabled:!bg-slate-300' : ''}
            >
              {pending ? <Spinner /> : null} {submitLabel}
            </Button>
          </footer>
        </form>
      ) : null}
    </dialog>
  );
}

/** A labelled form control. `hint` explains rules such as the server's minimum reason length. */
export function Field({ label, hint, children, htmlFor }: { label: string; hint?: ReactNode; children: ReactNode; htmlFor: string }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="block text-sm font-medium text-slate-800">
        {label}
      </label>
      <div className="mt-1">{children}</div>
      {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}
