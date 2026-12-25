import React from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  MessageSquare,
  LayoutDashboard,
  Terminal,
  FileText,
  Sliders,
  BarChart3,
  Settings,
  LogOut,
  LogIn,
  UserCheck,
  User as UserIcon,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface SidebarProps {
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ mobileOpen = false, onCloseMobile }) => {
  const navigate = useNavigate();
  const { user, loading, logout } = useAuth();

  const handleLogout = () => {
    logout();
    onCloseMobile?.();
    navigate('/login');
  };

  const navItems = [
    { to: '/chat', label: 'AI Chatbot', icon: MessageSquare },
    { to: '/dashboard', label: 'Overview Dashboard', icon: LayoutDashboard },
    { to: '/analyze', label: 'Analyze Sandbox', icon: Terminal },
    { to: '/logs', label: 'Security Audit Logs', icon: FileText },
    { to: '/rules', label: 'Rule Management', icon: Sliders },
    { to: '/evaluation', label: 'Model Evaluation', icon: BarChart3 },
    { to: '/settings', label: 'Gateway Settings', icon: Settings },
  ];

  const sidebarContent = (
    <aside className="w-64 bg-[#0f172a] border-r border-slate-800 flex flex-col justify-between shrink-0 h-screen">
      <div className="overflow-y-auto">
        {/* Brand header */}
        <div className="h-16 flex items-center justify-between px-6 border-b border-slate-800/80">
          <div className="flex items-center gap-3 min-w-0">
            <div className="p-2 rounded-lg bg-blue-500/10 text-blue-400 border border-blue-500/20 shrink-0">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h1 className="text-sm font-bold tracking-tight text-slate-100 font-mono truncate">
                AI FIREWALL
              </h1>
              <span className="text-[10px] text-slate-400 font-mono block truncate">
                v1.0.0 Hybrid Guard
              </span>
            </div>
          </div>
          {onCloseMobile && (
            <button
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="md:hidden p-1.5 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Navigation list */}
        <nav className="p-4 space-y-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => onCloseMobile?.()}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30 shadow-sm'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* User footer */}
      <div className="p-4 border-t border-slate-800/80 bg-slate-950/40">
        {loading ? (
          <span className="text-[11px] font-mono text-slate-400">Checking session...</span>
        ) : user ? (
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0">
                <UserCheck className="w-4 h-4 text-emerald-400" />
              </div>
              <div className="truncate">
                <span className="text-xs font-medium text-slate-200 block truncate">
                  {user.username}
                </span>
                <span className="text-[10px] font-mono text-emerald-400 block uppercase">
                  {user.role}
                </span>
              </div>
            </div>
            <button
              onClick={handleLogout}
              title="Logout"
              aria-label="Logout"
              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 transition shrink-0"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0">
                <UserIcon className="w-4 h-4 text-slate-400" />
              </div>
              <div className="truncate">
                <span className="text-xs font-medium text-slate-300 block truncate">
                  Guest
                </span>
                <span className="text-[10px] font-mono text-slate-500 block">
                  Not signed in
                </span>
              </div>
            </div>
            <Link
              to="/login"
              onClick={() => onCloseMobile?.()}
              className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-300 text-xs font-mono font-medium transition"
            >
              <LogIn className="w-3.5 h-3.5" />
              <span>Sign In</span>
            </Link>
          </div>
        )}
      </div>
    </aside>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <div className="hidden md:block sticky top-0 h-screen shrink-0">
        {sidebarContent}
      </div>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden flex">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-50 h-full">{sidebarContent}</div>
        </div>
      )}
    </>
  );
};
