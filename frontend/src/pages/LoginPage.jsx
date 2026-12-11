import { useState } from 'react';
import { Fuel, Lock, Mail } from 'lucide-react';
import { Button, Heading, Icon, Surface, Text, TextInput } from '../components/atoms';
import { BrandLogo, FormField } from '../components/molecules';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export function LoginPage() {
  const { login } = useAuth();
  const toast = useToast();
  const [email, setEmail] = useState('admin@mining.co.id');
  const [password, setPassword] = useState('password123');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const me = await login(email.trim(), password);
      toast.success(`Welcome back, ${me.full_name}.`);
    } catch (err) {
      toast.error(err.message || 'Sign in failed. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  const quickFill = (targetEmail) => {
    setEmail(targetEmail);
    setPassword('password123');
  };

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center p-4">
      <Surface elevation="md" className="w-full max-w-[460px] p-6 sm:p-8 flex flex-col gap-6">
        <div className="w-full h-[3px] bg-sky -mt-6 sm:-mt-8 mb-1" />

        <div className="flex flex-col gap-2">
          <BrandLogo name="FuelFlow" icon={Fuel} />
          <Heading as="h1" size="lg" className="mt-2">
            Sign In to FIMCS Fuel Workspace
          </Heading>
          <Text size="sm" tone="muted">
            Mining Fuel Management System — KPI Summary, Fuel Transactions, Multi-Station Reports &amp; AI Meter OCR
          </Text>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <FormField id="login-email" label="Work Email" required>
            <TextInput
              id="login-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@mining.co.id"
              leftIcon={<Icon as={Mail} size="sm" />}
              required
            />
          </FormField>

          <FormField id="login-password" label="Password" required>
            <TextInput
              id="login-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              leftIcon={<Icon as={Lock} size="sm" />}
              required
            />
          </FormField>

          <Button type="submit" variant="primary" fullWidth disabled={submitting} className="mt-2">
            {submitting ? 'Signing in...' : 'Sign In'}
          </Button>
        </form>

        <div className="bg-sky-tint p-3.5 text-[12px] text-ink-secondary leading-[1.6] flex flex-col gap-1.5">
          <div className="font-bold text-brand">Demo Accounts (Password: password123)</div>
          <div className="flex flex-wrap gap-1.5 mt-0.5">
            {[
              { label: 'Admin / Supt', email: 'admin@mining.co.id' },
              { label: 'Fuel Validator', email: 'validator.fuel@mining.co.id' },
              { label: 'Fuelman (PIT50L)', email: 'fuelman1@mining.co.id' },
              { label: 'Supervisor Ops', email: 'superior.ops@mining.co.id' },
            ].map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => quickFill(acc.email)}
                className="bg-surface shadow-xs px-2.5 py-1 text-[12px] font-bold text-brand hover:bg-sky-soft cursor-pointer"
              >
                {acc.label}
              </button>
            ))}
          </div>
          <div className="text-ink-muted mt-0.5">SSO enabled via Mining Operations Platform Gateway.</div>
        </div>
      </Surface>
    </div>
  );
}
