import { useNavigate } from "react-router-dom";
import { ArrowLeft, Layers } from "lucide-react";

export function ModulePlaceholderPage({ module }) {
  const navigate = useNavigate();
  const Icon = module.icon;

  return (
    <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-800/80 dark:bg-[#0e1422]">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400">
        <Icon className="h-7 w-7" />
      </div>

      <span className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
        <Layers className="h-3.5 w-3.5" />
        Scheduled for Phase {module.phase}
      </span>

      <h2 className="mt-3 text-xl font-semibold tracking-tight">
        {module.label}
      </h2>
      <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
        {module.description}
      </p>

      <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-left text-xs text-slate-600 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-400">
        This route is registered and verified in the Phase 1 navigation shell.
        Data models, API endpoints, and interactive workflows for{" "}
        <span className="font-semibold text-slate-800 dark:text-slate-200">
          {module.label}
        </span>{" "}
        will be built in Phase {module.phase} after Phase 1 acceptance criteria
        are approved.
      </div>

      <button
        type="button"
        onClick={() => navigate("/")}
        className="mt-6 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Dashboard
      </button>
    </div>
  );
}
