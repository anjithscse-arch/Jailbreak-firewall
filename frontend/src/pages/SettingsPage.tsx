import React, { useEffect, useState } from 'react';
import { Sliders, Shield, Server, Activity } from 'lucide-react';
import axios from 'axios';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorMessage } from '../components/ErrorMessage';

interface DisplaySettings {
  default_ml_threshold: number;
  review_threshold: number;
  rule_block_threshold: number;
  transformer_block_threshold: number;
  transformer_review_threshold: number;
  binary_model_backend: string;
  binary_model_variant: string;
  secure_mode: boolean;
  log_full_prompts: boolean;
  max_prompt_length: number;
  llm_provider: string;
  ollama_model: string;
  openai_model: string;
  session_enabled: boolean;
  session_noise_floor: number;
  rate_limit_enabled: boolean;
  rate_limit_window_seconds: number;
  rate_limit_login_max: number;
  rate_limit_analyze_max: number;
  rate_limit_batch_max: number;
  rate_limit_chat_max: number;
}

export const SettingsPage: React.FC = () => {
  const [live, setLive] = useState<DisplaySettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = () => {
    setLoading(true);
    setError(null);
    axios
      .get('/api/health/components')
      .then((res) => {
        const ds = res.data?.components?.display_settings;
        if (!ds) {
          setError('Live settings were not returned by the gateway.');
          setLive(null);
        } else {
          setLive(ds);
        }
      })
      .catch(() => setError('Failed to fetch live gateway settings.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadSettings();
  }, []);

  if (loading) {
    return <LoadingSpinner message="Loading live gateway settings..." />;
  }

  if (error || !live) {
    return <ErrorMessage message={error || 'Settings unavailable.'} onRetry={loadSettings} />;
  }

  const blockThreshold =
    live.binary_model_backend === 'transformer'
      ? live.transformer_block_threshold
      : live.default_ml_threshold;
  const reviewThreshold =
    live.binary_model_backend === 'transformer'
      ? live.transformer_review_threshold
      : live.review_threshold;

  return (
    <div className="space-y-6 md:space-y-8 max-w-4xl">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-6">
        <div>
          <h2 className="text-xl md:text-2xl font-bold tracking-tight text-slate-100 font-mono">
            GATEWAY SYSTEM SETTINGS
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Live non-secret detection thresholds, active upstream LLM adapter, and privacy/rate-limit policies.
          </p>
        </div>
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs font-mono text-amber-300">
          Display only. Change settings in the .env file and restart.
        </div>
      </div>

      <div className="space-y-6">
        {/* Detection Thresholds Card */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 md:p-6 backdrop-blur-sm space-y-5">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <Sliders className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-slate-200 font-mono">
              Detection &amp; Risk Scoring Thresholds ({live.binary_model_backend} / {live.binary_model_variant})
            </h3>
          </div>

          <div className="space-y-4 text-xs font-mono">
            <div>
              <div className="flex justify-between items-center mb-1.5">
                <span className="text-slate-300">Block Threshold (Risk Score &gt;=):</span>
                <span className="text-rose-400 font-bold">{blockThreshold.toFixed(live.binary_model_backend === 'transformer' ? 4 : 2)}</span>
              </div>
              <input
                type="range"
                min={0.5}
                max={0.95}
                step={0.01}
                value={blockThreshold}
                disabled
                className="w-full accent-rose-500 bg-slate-800 opacity-70 cursor-not-allowed"
              />
              <span className="text-[10px] text-slate-500">
                Prompts meeting this threshold are blocked and never sent to the LLM.
              </span>
            </div>

            <div>
              <div className="flex justify-between items-center mb-1.5">
                <span className="text-slate-300">Review Threshold (Risk Score &gt;=):</span>
                <span className="text-amber-400 font-bold">{reviewThreshold.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.3}
                max={0.7}
                step={0.01}
                value={reviewThreshold}
                disabled
                className="w-full accent-amber-500 bg-slate-800 opacity-70 cursor-not-allowed"
              />
              <span className="text-[10px] text-slate-500">
                Session noise floor: {live.session_noise_floor.toFixed(2)} | Multi-turn memory: {live.session_enabled ? 'Enabled' : 'Disabled'}
              </span>
            </div>

            <div className="pt-2 border-t border-slate-800/80">
              <label className="flex items-center gap-3 cursor-not-allowed opacity-80">
                <input
                  type="checkbox"
                  checked={live.secure_mode}
                  disabled
                  className="rounded border-slate-700 bg-slate-800 text-blue-600 cursor-not-allowed"
                />
                <div>
                  <span className="text-slate-200 font-semibold block">Enforce Strict Secure Mode</span>
                  <span className="text-[10px] text-slate-500 block">
                    When enabled, any prompt flagged for REVIEW is immediately BLOCKED.
                  </span>
                </div>
              </label>
            </div>
          </div>
        </div>

        {/* LLM Adapter Gateway Card */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 md:p-6 backdrop-blur-sm space-y-5">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <Server className="w-4 h-4 text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-200 font-mono">
              Upstream Large Language Model (LLM) Gateway
            </h3>
          </div>

          <div className="space-y-4 text-xs font-mono">
            <div>
              <label className="text-slate-300 block mb-1.5">Active Upstream Provider:</label>
              <select
                value={live.llm_provider}
                disabled
                className="w-full bg-slate-950 border border-slate-800 rounded-lg p-2.5 text-slate-200 opacity-75 cursor-not-allowed"
              >
                <option value="mock">Mock Adapter (Built-in offline demo simulation)</option>
                <option value="ollama">Ollama (Local LLMs: {live.ollama_model})</option>
                <option value="openai">OpenAI Compatible ({live.openai_model})</option>
                <option value="rest">Generic REST API (Custom enterprise endpoint)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Privacy & Ingestion Controls */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 md:p-6 backdrop-blur-sm space-y-5">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <Shield className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-slate-200 font-mono">
              Privacy &amp; Ingestion Guardrails
            </h3>
          </div>

          <div className="space-y-4 text-xs font-mono">
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-slate-300 block">Maximum Allowed Prompt Length:</label>
              <input
                type="number"
                value={live.max_prompt_length}
                readOnly
                disabled
                className="w-36 bg-slate-950 border border-slate-800 rounded px-3 py-2 text-slate-200 opacity-75 cursor-not-allowed"
              />
              <span className="text-[10px] text-slate-500">characters</span>
            </div>

            <label className="flex items-center gap-3 cursor-not-allowed opacity-80 pt-2">
              <input
                type="checkbox"
                checked={live.log_full_prompts}
                disabled
                className="rounded border-slate-700 bg-slate-800 text-blue-600 cursor-not-allowed"
              />
              <div>
                <span className="text-slate-200 font-semibold block">Store Full Raw Prompts in Audit Logs</span>
                <span className="text-[10px] text-slate-500 block">
                  When disabled (recommended), prompts are sanitized and truncated to prevent credential leakage.
                </span>
              </div>
            </label>
          </div>
        </div>

        {/* Rate Limits Card */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 md:p-6 backdrop-blur-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <Activity className="w-4 h-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-slate-200 font-mono">
              In-Memory Rate Limits ({live.rate_limit_enabled ? `Enabled · ${live.rate_limit_window_seconds}s window` : 'Disabled'})
            </h3>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3">
              <span className="text-slate-500 block text-[10px]">Login</span>
              <span className="text-slate-200 font-bold">{live.rate_limit_login_max}</span>
            </div>
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3">
              <span className="text-slate-500 block text-[10px]">Analyze</span>
              <span className="text-slate-200 font-bold">{live.rate_limit_analyze_max}</span>
            </div>
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3">
              <span className="text-slate-500 block text-[10px]">Batch</span>
              <span className="text-slate-200 font-bold">{live.rate_limit_batch_max}</span>
            </div>
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3">
              <span className="text-slate-500 block text-[10px]">Chat</span>
              <span className="text-slate-200 font-bold">{live.rate_limit_chat_max}</span>
            </div>
          </div>
        </div>

        {/* Read-only notice */}
        <div className="pt-2">
          <span className="text-[11px] font-mono text-slate-400">
            Display only. Change settings in the .env file and restart.
          </span>
        </div>
      </div>
    </div>
  );
};
