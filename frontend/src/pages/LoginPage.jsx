import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { GraduationCap, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { getErrorMessage } from '../api/client';
import { getRoleHomePath } from '../utils/format';
import Button from '../components/Button';
import FormInput from '../components/FormInput';

const DEMO_ACCOUNTS = [
  { label: 'Teacher', email: 'teacher1@edutrack.edu' },
  { label: 'Student', email: 'student1@edutrack.edu' },
  { label: 'Parent', email: 'parent1@edutrack.edu' },
];

export default function LoginPage() {
  const { login } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const profile = await login(email.trim(), password);
      if (profile) {
        showToast(`Welcome back, ${profile.full_name}`);
        navigate(getRoleHomePath(profile.role), { replace: true });
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Invalid credentials'));
    } finally {
      setSubmitting(false);
    }
  }

  function fillDemo(demoEmail) {
    setEmail(demoEmail);
    setPassword('Demo@123');
    setError('');
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-b from-slate-50 via-blue-50/40 to-slate-100 px-4 py-10">
      <div className="w-full max-w-md">
        {/* Clean Brand Header */}
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 to-blue-800 text-white shadow-md shadow-blue-600/20">
            <GraduationCap className="h-6 w-6" />
          </div>
          <h1 className="mt-3 text-2xl font-extrabold tracking-tight text-slate-900">EduTrack</h1>
          <p className="mt-1 text-sm text-slate-500">Academic Management Portal</p>
        </div>

        {/* Simple Professional Sign-In Card */}
        <div className="rounded-2xl border border-slate-200/90 bg-white p-7 shadow-xl shadow-slate-200/60 sm:p-8">
          <div className="mb-5">
            <h2 className="text-lg font-bold text-slate-900">Sign in to your account</h2>
            <p className="mt-0.5 text-xs text-slate-500">Enter your institutional email and password</p>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <FormInput
              label="Email Address"
              type="email"
              placeholder="name@edutrack.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              required
            />

            <div className="relative">
              <FormInput
                label="Password"
                type={showPassword ? 'text' : 'password'}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                className="[&_input]:pr-10"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute right-3 top-[29px] text-slate-400 transition hover:text-slate-600"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>

            <Button type="submit" loading={submitting} size="lg" className="w-full mt-1">
              Sign In
            </Button>
          </form>

          {/* Subtle Demo Role Pills */}
          <div className="mt-6 border-t border-slate-100 pt-4">
            <div className="mb-2.5 flex items-center justify-between text-[11px] text-slate-400">
              <span className="font-semibold uppercase tracking-wider">Demo Accounts</span>
              <span>Pass: Demo@123</span>
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => {
                const active = email === acc.email;
                return (
                  <button
                    key={acc.label}
                    type="button"
                    onClick={() => fillDemo(acc.email)}
                    className={`rounded-lg border py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'border-blue-600 bg-blue-50 text-blue-700'
                        : 'border-slate-200 bg-slate-50/70 text-slate-600 hover:border-blue-300 hover:bg-blue-50/40 hover:text-blue-700'
                    }`}
                  >
                    {acc.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <p className="mt-6 text-center text-xs text-slate-400">
          EduTrack • Student, Faculty &amp; Academic Management System
        </p>
      </div>
    </div>
  );
}
