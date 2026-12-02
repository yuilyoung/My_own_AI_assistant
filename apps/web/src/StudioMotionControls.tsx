import type { ExpressionCue, MotionCue } from "./avatar-motion";
export type StudioCue = { emotion: ExpressionCue; gesture: MotionCue };

const motions = [
  { label: "고개 숙이기", emotion: "happy", gesture: "bow" },
  { label: "인사하기", emotion: "happy", gesture: "greeting" },
  { label: "끄덕이기", emotion: "thoughtful", gesture: "nod" },
  { label: "갸웃하기", emotion: "curious", gesture: "tilt" },
  { label: "가리키기", emotion: "thoughtful", gesture: "point" },
] as const satisfies readonly (StudioCue & { label: string })[];

export function StudioMotionControls({
  disabled = false,
  onMotion,
}: {
  disabled?: boolean;
  onMotion: (cue: StudioCue) => void;
}) {
  return (
    <div className="studio-motions" role="group" aria-label="아바타 동작">
      {motions.map(({ label, emotion, gesture }) => (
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
