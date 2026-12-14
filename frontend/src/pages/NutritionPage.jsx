import { useCallback, useEffect, useState } from "react";
import { Apple, Droplets, Plus, Trash2 } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { api } from "../services/apiClient";

export function NutritionPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [composerOpen, setComposerOpen] = useState(false);
  const [name, setName] = useState("");
  const [mealType, setMealType] = useState("lunch");
  const [calories, setCalories] = useState("");
  const [proteinG, setProteinG] = useState("");
  const [isEstimated, setIsEstimated] = useState(false);

  const loadNutrition = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getNutrition();
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load nutrition data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadNutrition();
  }, [loadNutrition]);

  async function handleLogMeal(e) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await api.logMeal({
        name: name.trim(),
        meal_type: mealType,
        calories: Number(calories) || 0,
        protein_g: Number(proteinG) || 0,
        is_estimated: isEstimated,
      });
      setName("");
      setCalories("");
      setProteinG("");
      setIsEstimated(false);
      setComposerOpen(false);
      await loadNutrition();
    } catch (err) {
      setError(err.message || "Failed to log meal");
    }
  }

  async function handleAddWater(amountMl) {
    try {
      await api.logWater({ amount_ml: amountMl });
      await loadNutrition();
    } catch (err) {
      setError(err.message || "Failed to log water intake");
    }
  }

  async function handleDeleteMeal(id) {
    try {
      await api.deleteMeal(id);
      await loadNutrition();
    } catch (err) {
      setError(err.message || "Failed to delete meal");
    }
  }

  const calPct = data
    ? Math.min(
        100,
        Math.round(
          (data.totals.calories / Math.max(1, data.goals.daily_calories_target)) *
            100
        )
      )
    : 0;
  const waterPct = data
    ? Math.min(
        100,
        Math.round(
          (data.totals.water_ml / Math.max(1, data.goals.daily_water_ml_target)) *
            100
        )
      )
    : 0;

  return (
    <div className="space-y-4">
      {/* Compact Overview Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-surface px-5 py-4 shadow-soft">
        <div className="flex flex-wrap items-center gap-6 text-xs">
          <div className="min-w-[130px]">
            <div className="flex items-center justify-between text-ink-muted">
              <span>Calories</span>
              <span className="font-medium text-ink">
                {data ? `${data.totals.calories}/${data.goals.daily_calories_target}` : "—"}
              </span>
            </div>
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${calPct}%` }}
              />
            </div>
          </div>

          <div className="min-w-[130px]">
            <div className="flex items-center justify-between text-ink-muted">
              <span className="flex items-center gap-1">
                <Droplets className="h-3 w-3 text-accent" />
                Water
              </span>
              <span className="font-medium text-ink">
                {data ? `${data.totals.water_ml}/${data.goals.daily_water_ml_target} ml` : "—"}
              </span>
            </div>
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
              <div
                className="h-full rounded-full bg-status-success"
                style={{ width: `${waterPct}%` }}
              />
            </div>
          </div>

          <div>
            <span className="text-ink-muted">Protein</span>
            <p className="mt-0.5 text-sm font-semibold text-ink">
              {data ? `${data.totals.protein_g} g` : "—"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button type="button" size="sm" onClick={() => handleAddWater(250)}>
            +250 ml
          </Button>
          <Button type="button" size="sm" onClick={() => handleAddWater(500)}>
            +500 ml
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => setComposerOpen((prev) => !prev)}
          >
            <Plus className="h-3.5 w-3.5" />
            Log Meal
          </Button>
        </div>
      </div>

      {composerOpen && (
        <form
          onSubmit={handleLogMeal}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-6">
            <input
              type="text"
              autoFocus
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Meal name"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none md:col-span-2"
            />
            <select
              value={mealType}
              onChange={(e) => setMealType(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            >
              <option value="breakfast">Breakfast</option>
              <option value="lunch">Lunch</option>
              <option value="dinner">Dinner</option>
              <option value="snack">Snack</option>
            </select>
            <input
              type="number"
              min={0}
              value={calories}
              onChange={(e) => setCalories(e.target.value)}
              placeholder="Calories"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="number"
              min={0}
              step="0.5"
              value={proteinG}
              onChange={(e) => setProteinG(e.target.value)}
              placeholder="Protein (g)"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <Button type="submit" variant="primary">
              Save
            </Button>
          </div>
          <label className="mt-2.5 inline-flex items-center gap-2 text-xs text-ink-muted">
            <input
              type="checkbox"
              checked={isEstimated}
              onChange={(e) => setIsEstimated(e.target.checked)}
            />
            Approximate / estimated nutrition values
          </label>
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-soft">
        {loading ? (
          <p className="py-10 text-center text-xs text-ink-muted">
            Loading meals...
          </p>
        ) : !data || data.meals.length === 0 ? (
          <EmptyState
            icon={Apple}
            title="No meals logged today"
            description="Track meals and water intake with clear distinction between entered and estimated values."
            action={
              <Button
                type="button"
                size="sm"
                onClick={() => setComposerOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Log Meal
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {data.meals.map((m) => (
              <li
                key={m.id}
                className="group flex items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-canvas/60"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[13px] font-medium text-ink">
                      {m.name}
                    </span>
                    <Badge tone={m.is_estimated ? "warning" : "success"}>
                      {m.is_estimated ? "Estimated" : "User-entered"}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-xs capitalize text-ink-muted">
                    {m.meal_type} · {m.calories} kcal · {m.protein_g}g protein
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteMeal(m.id)}
                  className="rounded-md p-1 text-ink-muted opacity-0 transition-opacity hover:text-status-danger group-hover:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
