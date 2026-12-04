import type { ExpressionCue, MotionCue } from "./avatar-motion";
export type StudioCue = { emotion: ExpressionCue; gesture: MotionCue };

const motions = [
  { label: "인사하기", emotion: "happy", gesture: "bow" },
  { label: "손인사", emotion: "happy", gesture: "greeting" },
  { label: "끄덕이기", emotion: "thoughtful", gesture: "nod" },
  { label: "갸웃하기", emotion: "curious", gesture: "tilt" },
  { label: "가리키기", emotion: "thoughtful", gesture: "point" },
] as const satisfies readonly (StudioCue & { label: string })[];

export function StudioMotionControls({
  disabled = false,
  available,
  onMotion,
}: {
  disabled?: boolean;
  available?: Partial<Record<MotionCue, string>>;
  onMotion: (cue: StudioCue) => void;
}) {
  const activeMotions = motions.filter(
    ({ gesture }) => !available || available[gesture],
  );
  if (!activeMotions.length) return null;
  return (
    <div className="studio-motions" role="group" aria-label="아바타 동작">
      {activeMotions.map(({ label, emotion, gesture }) => (
        <button
          key={gesture}
          type="button"
          data-motion={gesture}
          disabled={disabled}
          onClick={() => onMotion({ emotion, gesture })}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
