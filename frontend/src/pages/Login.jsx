import React, { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Globe, Lock, Mail, Loader2, AlertCircle, User, ShieldCheck } from 'lucide-react';

const Login = () => {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [role, setRole] = useState('Employee'); // 'Employee' or 'Admin'
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // Determine where to redirect after successful authentication
  const from = location.state?.from?.pathname || "/";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    
    // Quick validation
    if (!email.trim() || !password) {
      setError('Please fill in all required fields.');
      return;
    }

    if (isRegister) {
      if (!confirmPassword) {
        setError('Please confirm your password.');
        return;
      }
      if (password !== confirmPassword) {
        setError('Passwords do not match. Please ensure both passwords are identical.');
        return;
      }
      if (password.length < 6) {
        setError('Password must be at least 6 characters long.');
        return;
      }
    }

    setLoading(true);

    if (isRegister) {
      const result = await register({
        email: email.trim(),
        password,
        confirmPassword,
        role
      });
      setLoading(false);

      if (result.success) {
        navigate(from, { replace: true });
      } else {
        setError(result.message);
      }
    } else {
      const result = await login(email.trim(), password);
      setLoading(false);

      if (result.success) {
        navigate(from, { replace: true });
      } else {
        setError(result.message);
      }
    }
  };

  const handleToggleMode = () => {
    setIsRegister(!isRegister);
    setError('');
    setPassword('');
    setConfirmPassword('');
  };

  return (
    <div className="flex items-center justify-center min-h-screen bg-slate-900 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-emerald-950 via-slate-900 to-slate-950 px-4 py-8">
      
      {/* Background decoration blur bubbles */}
      <div className="absolute top-1/4 left-1/4 w-72 h-72 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-1/4 right-1/4 w-80 h-80 bg-sky-500/10 rounded-full blur-3xl pointer-events-none" />

      {/* Auth Card */}
      <div className="w-full max-w-md p-8 rounded-3xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-xl shadow-2xl transition-all">
        
        {/* Header Branding */}
        <div className="flex flex-col items-center mb-6">
          <div className="p-3.5 rounded-2xl bg-emerald-500 text-white shadow-xl shadow-emerald-500/20 mb-4 animate-bounce">
            <Globe className="w-8 h-8" />
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white text-center">
            {isRegister ? 'Create EcoSphere Account' : 'Welcome to EcoSphere'}
          </h2>
          <p className="text-xs text-slate-400 mt-1.5 text-center">
            {isRegister ? 'Register to start tracking ESG metrics' : 'ESG Management & Compliance Platform'}
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="flex p-1 mb-6 rounded-2xl bg-slate-950/80 border border-slate-800">
          <button
            type="button"
            onClick={() => { if (isRegister) handleToggleMode(); }}
            className={`flex-1 py-2 text-xs font-semibold rounded-xl transition-all ${
              !isRegister
                ? 'bg-emerald-500 text-white shadow-md shadow-emerald-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => { if (!isRegister) handleToggleMode(); }}
            className={`flex-1 py-2 text-xs font-semibold rounded-xl transition-all ${
              isRegister
                ? 'bg-emerald-500 text-white shadow-md shadow-emerald-500/20'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Create Account
          </button>
        </div>

        {/* Error Callout */}
        {error && (
          <div className="flex items-center space-x-2.5 p-3.5 mb-6 text-xs text-rose-400 bg-rose-950/30 border border-rose-800/40 rounded-xl">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-[11px] font-bold text-slate-300 uppercase tracking-wider mb-1.5">
              Email Address
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-slate-500">
                <Mail className="w-4 h-4" />
              </span>
              <input
                type="email"
                required
                placeholder="you@ecosphere.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full pl-10 pr-4 py-2.5 text-xs text-white rounded-xl bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 outline-none transition-all placeholder:text-slate-600"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-300 uppercase tracking-wider mb-1.5">
              Password
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-slate-500">
                <Lock className="w-4 h-4" />
              </span>
              <input
                type="password"
                required
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full pl-10 pr-4 py-2.5 text-xs text-white rounded-xl bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 outline-none transition-all placeholder:text-slate-600"
              />
            </div>
          </div>

          {/* Confirm Password (Registration Mode Only) */}
          {isRegister && (
            <div>
              <label className="block text-[11px] font-bold text-slate-300 uppercase tracking-wider mb-1.5">
                Confirm Password
              </label>
              <div className="relative">
                <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-slate-500">
                  <Lock className="w-4 h-4" />
                </span>
                <input
                  type="password"
                  required
                  placeholder="Repeat your password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full pl-10 pr-4 py-2.5 text-xs text-white rounded-xl bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 outline-none transition-all placeholder:text-slate-600"
                />
              </div>
            </div>
          )}

          {/* Role Choice (Registration Mode Only) */}
          {isRegister && (
            <div>
              <label className="block text-[11px] font-bold text-slate-300 uppercase tracking-wider mb-1.5">
                Select Role
              </label>
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => setRole('Employee')}
                  className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between ${
                    role === 'Employee'
                      ? 'bg-emerald-500/10 border-emerald-500 text-white shadow-sm shadow-emerald-500/20'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center space-x-2">
                    <User className={`w-4 h-4 ${role === 'Employee' ? 'text-emerald-400' : 'text-slate-500'}`} />
                    <span className="text-xs font-bold">Employee</span>
                  </div>
                  <span className="block text-[10px] text-slate-400 mt-1">
                    ESG Tracking & CSR
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setRole('Admin')}
                  className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between ${
                    role === 'Admin'
                      ? 'bg-emerald-500/10 border-emerald-500 text-white shadow-sm shadow-emerald-500/20'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center space-x-2">
                    <ShieldCheck className={`w-4 h-4 ${role === 'Admin' ? 'text-emerald-400' : 'text-slate-500'}`} />
                    <span className="text-xs font-bold">Admin</span>
                  </div>
                  <span className="block text-[10px] text-slate-400 mt-1">
                    Full Governance
                  </span>
                </button>
              </div>
            </div>
          )}

          <div className="pt-2">
            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 px-4 bg-emerald-500 hover:bg-emerald-600 text-white font-semibold text-xs rounded-xl shadow-lg shadow-emerald-500/20 active:translate-y-px transition-all flex items-center justify-center space-x-2"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{isRegister ? 'Creating Account...' : 'Logging in...'}</span>
                </>
              ) : (
                <span>{isRegister ? 'Create Account' : 'Access EcoSphere'}</span>
              )}
            </button>
          </div>
        </form>

        {/* Mode Toggle Link */}
        <div className="text-center mt-5">
          <button
            type="button"
            onClick={handleToggleMode}
            className="text-xs text-emerald-400 hover:text-emerald-300 font-medium transition-colors"
          >
            {isRegister
              ? 'Already have an account? Sign in here'
              : "Don't have an account? Create an account"}
          </button>
        </div>

        {/* Demo Helper Info Box (Sign In Mode Only) */}
        {!isRegister && (
          <div className="mt-6 pt-5 border-t border-slate-800/80">
            <span className="block text-[10px] text-center text-slate-500 uppercase tracking-widest font-semibold mb-3">
              Demo Credentials
            </span>
            <div className="grid grid-cols-2 gap-3 text-[10px]">
              <div className="p-2.5 rounded-xl bg-slate-950/40 border border-slate-800/50">
                <span className="block font-bold text-slate-300">Admin Account</span>
                <span className="block text-slate-500 mt-0.5 truncate">admin@ecosphere.com</span>
                <span className="block text-slate-500">pass: admin123</span>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-950/40 border border-slate-800/50">
                <span className="block font-bold text-slate-300">Employee Account</span>
                <span className="block text-slate-500 mt-0.5 truncate">employee@ecosphere.com</span>
                <span className="block text-slate-500">pass: employee123</span>
              </div>
            </div>
          </div>
        )}

      </div>
    </div>
  );
};

export default Login;
