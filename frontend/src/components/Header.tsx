import React, { useState, useEffect } from 'react';
import { Cpu, Shield, Menu } from 'lucide-react';
import axios from 'axios';

interface HeaderProps {
  onOpenMobileMenu?: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onOpenMobileMenu }) => {
  const [health, setHealth] = useState<any>(null);
  const [healthError, setHealthError] = useState<boolean>(false);

  useEffect(() => {
    axios
      .get('/api/health/components')
      .then((res) => {
        setHealth(res.data);
        setHealthError(false);
      })
      .catch(() => {
        setHealth(null);
        setHealthError(true);
      });
  }, []);

  const overallStatus = healthError ? 'offline' : health?.status || 'loading';
  const badgeClasses =
    overallStatus === 'ok'
      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
      : overallStatus === 'degraded'
      ? 'bg-amber-500/10 border-amber-500/30 text-amber-300'
      : overallStatus === 'offline'
      ? 'bg-rose-500/10 border-rose-500/30 text-rose-400'
      : 'bg-slate-800 border-slate-700 text-slate-400';

  const statusLabel =
    overallStatus === 'ok'
      ? 'Gateway Active'
      : overallStatus === 'degraded'
      ? 'Gateway Degraded'
      : overallStatus === 'offline'
      ? 'Gateway Offline'
      : 'Checking...';

  const mlComp = health?.components?.ml_classifier;
  const backendLabel = mlComp?.binary_backend ? ` (${mlComp.binary_backend})` : '';

  return (
    <header className="h-16 border-b border-slate-800/80 bg-[#0a0f1d]/80 backdrop-blur-md px-4 md:px-8 flex items-center justify-between gap-2 sticky top-0 z-10 min-w-0">
      <div className="flex items-center gap-2.5 min-w-0">
        {onOpenMobileMenu && (
          <button
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="md:hidden p-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white shrink-0"
          >
            <Menu className="w-4 h-4" />
          </button>
        )}
        <span className="hidden sm:inline text-xs font-mono font-medium text-slate-400 shrink-0">
          Academic Project:
        </span>
        <span className="text-[11px] sm:text-xs font-semibold text-slate-200 bg-slate-800/80 border border-slate-700/60 px-2.5 py-1 rounded-md truncate">
          AI Prompt Firewall
          <span className="hidden lg:inline"> — Prompt Injection &amp; Jailbreak Detection</span>
        </span>
      </div>

      <div className="flex items-center gap-2 md:gap-4 text-[11px] md:text-xs font-mono shrink-0">
        {/* Gateway Status Badge */}
        <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${badgeClasses}`}>
          <span className="relative flex h-2 w-2 shrink-0">
            {overallStatus === 'ok' && (
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
            )}
            <span
              className={`relative inline-flex rounded-full h-2 w-2 ${
                overallStatus === 'ok'
                  ? 'bg-emerald-500'
                  : overallStatus === 'degraded'
                  ? 'bg-amber-400'
                  : overallStatus === 'offline'
                  ? 'bg-rose-500'
                  : 'bg-slate-500'
              }`}
            ></span>
          </span>
          <span className="whitespace-nowrap">{statusLabel}</span>
        </div>

        {/* Model info */}
        <div className="hidden md:flex items-center gap-1.5 text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-lg">
          <Cpu className="w-3.5 h-3.5 text-blue-400 shrink-0" />
          <span>
            {mlComp?.model_version || 'unavailable'}
            {backendLabel}
          </span>
        </div>

        {/* Upstream LLM provider */}
        <div className="hidden lg:flex items-center gap-1.5 text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-lg">
          <Shield className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
          <span>LLM: {health?.components?.llm_gateway?.default_provider || 'unavailable'}</span>
        </div>
      </div>
    </header>
  );
};
