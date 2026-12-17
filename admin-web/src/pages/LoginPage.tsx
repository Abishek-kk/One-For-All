import { zodResolver } from '@hookform/resolvers/zod';
import { AlertCircle, ArrowRight, Eye, EyeOff, FlaskConical, Info } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Navigate, useLocation } from 'react-router-dom';
import { z } from 'zod';

import { useAuth } from '@/auth/useAuth';
import { Button } from '@/components/ui/Button';
import { Logo } from '@/components/ui/Logo';
import { Spinner } from '@/components/ui/States';
import { isDemoAvailable, isServerConfigured } from '@/config';
import { DEPARTMENTS } from '@/lib/departments';

const EMPLOYEE_ID = /^[A-Za-z]{2,4}-?\d{3,8}$/;

const schema = z.object({
  identifier: z
    .string()
    .trim()
    .min(1, 'Enter your work email or employee ID.')
    .superRefine((value, ctx) => {
      if (value.includes('@')) {
        if (!z.email().safeParse(value).success) ctx.addIssue({ code: 'custom', message: 'Enter a valid work email, e.g. name@department.gov.' });
      } else if (EMPLOYEE_ID.test(value)) {
        ctx.addIssue({
          code: 'custom',
          message: 'Sign-in by employee ID is not available on the Urban ATC server yet. Use the work email on your account.',
        });
      } else {
        ctx.addIssue({ code: 'custom', message: 'Enter a work email (name@…) or an employee ID such as WM-10482.' });
      }
    }),
  password: z.string().min(1, 'Enter your password.').min(6, 'Passwords have at least 6 characters.'),
});

type FormValues = z.infer<typeof schema>;

const inputClass =
  'block w-full rounded-md border bg-white px-3 py-2.5 text-sm text-slate-900 shadow-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 disabled:bg-slate-50';

function BrandPanel() {
  return (
    <div className="relative hidden flex-col justify-between overflow-hidden bg-brand-900 p-10 text-white lg:flex">
      <Logo inverse subtitle="City Services Coordination" />
      <div className="max-w-md">
        <p className="text-xs font-medium uppercase tracking-[0.14em] text-sky-200/80">Administration console</p>
        <h2 className="mt-3 text-3xl font-semibold leading-tight tracking-tight">
          One operational picture for the city’s field services.
        </h2>
        <p className="mt-4 text-sm leading-6 text-brand-100/75">
          Review incident reports and planned work, follow the central agent’s prioritisation and coordinate departments from a single
          console.
        </p>
      </div>
      <ul className="grid grid-cols-2 gap-3 text-sm">
        {DEPARTMENTS.map(({ code, name, icon: Icon }) => (
          <li key={code} className="flex items-center gap-2.5 rounded-md border border-white/10 bg-white/5 px-3 py-2.5 text-brand-100/90">
            <Icon className="size-4 text-sky-200" aria-hidden strokeWidth={1.75} />
            {name}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function LoginPage() {
  const { state, signIn, startDemo } = useAuth();
  const location = useLocation();
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema), mode: 'onTouched' });

  if (state.status === 'signed_in') {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from && from !== '/login' ? from : '/dashboard'} replace />;
  }

  const notice = state.status === 'signed_out' ? state.notice : undefined;

  const onSubmit = handleSubmit(async ({ identifier, password }) => {
    setFormError(null);
    try {
      const result = await signIn(identifier, password);
      if (!result.ok) setFormError(result.message);
    } catch {
      setFormError('Unable to sign in right now. Try again.');
    }
  });

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <BrandPanel />
      <main className="flex items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Sign in</h1>
          <p className="mt-1.5 text-sm text-slate-500">For department and central administrators.</p>

          {notice && !formError ? (
            <div role="status" className="mt-6 flex gap-2.5 rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-700">
              <Info className="mt-0.5 size-4 shrink-0 text-slate-500" aria-hidden />
              {notice}
            </div>
          ) : null}

          {formError ? (
            <div role="alert" className="mt-6 flex gap-2.5 rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              {formError}
            </div>
          ) : null}

          {isServerConfigured ? (
            <form onSubmit={onSubmit} noValidate className="mt-6 space-y-5">
              <div>
                <label htmlFor="identifier" className="mb-1.5 block text-sm font-medium text-slate-700">
                  Work email or employee ID
                </label>
                <input
                  id="identifier"
                  type="text"
                  inputMode="email"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="name@department.gov"
                  disabled={isSubmitting}
                  aria-invalid={errors.identifier ? true : undefined}
                  aria-describedby={errors.identifier ? 'identifier-error' : undefined}
                  className={`${inputClass} ${errors.identifier ? 'border-red-400 focus:ring-red-200' : 'border-slate-300 focus:border-brand-600 focus:ring-brand-100'}`}
                  {...register('identifier')}
                />
                {errors.identifier ? (
                  <p id="identifier-error" className="mt-1.5 text-xs leading-5 text-red-700">
                    {errors.identifier.message}
                  </p>
                ) : null}
              </div>

              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-slate-700">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    disabled={isSubmitting}
                    aria-invalid={errors.password ? true : undefined}
                    aria-describedby={errors.password ? 'password-error' : undefined}
                    className={`${inputClass} pr-11 ${errors.password ? 'border-red-400 focus:ring-red-200' : 'border-slate-300 focus:border-brand-600 focus:ring-brand-100'}`}
                    {...register('password')}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-md text-slate-500 hover:text-slate-800"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    aria-pressed={showPassword}
                  >
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
                {errors.password ? (
                  <p id="password-error" className="mt-1.5 text-xs text-red-700">
                    {errors.password.message}
                  </p>
                ) : null}
              </div>

              <Button type="submit" variant="primary" disabled={isSubmitting} className="w-full py-2.5">
                {isSubmitting ? (
                  <>
                    <Spinner /> Signing in…
                  </>
                ) : (
                  <>
                    Sign in <ArrowRight className="size-4" aria-hidden />
                  </>
                )}
              </Button>
              <p className="text-xs leading-5 text-slate-500">
                Your role and department come from your Urban ATC account. No account yet? Ask the central administrator to set one up.
              </p>
            </form>
          ) : (
            <div className="mt-6 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <p className="font-medium">Sign-in is not configured</p>
              <p className="mt-1 text-xs leading-5">
                Set <code className="font-mono">VITE_FIREBASE_API_KEY</code> in <code className="font-mono">admin-web/.env.local</code> and restart the
                dev server to sign in against the Urban ATC server.
              </p>
            </div>
          )}

          {isDemoAvailable ? (
            <div className="mt-8 border-t border-slate-200 pt-6">
              <Button variant="secondary" onClick={startDemo} className="w-full">
                <FlaskConical className="size-4" aria-hidden /> Open demo preview
              </Button>
              <p className="mt-2 text-center text-xs text-slate-500">Invented sample data, clearly labelled. No server needed.</p>
            </div>
          ) : null}
        </div>
      </main>
    </div>
  );
}
