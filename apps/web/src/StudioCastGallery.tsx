import { avatarNames, type AvatarCharacter } from "./avatar-cast";
import type { Cast3DId } from "./CastModel3D";
import { castMedia } from "./cast-video";
import { cast3DIds, cast3DProfiles } from "./cast3d-profiles";
import hanaCard from "./portraits/cards/hana.webp";
import isolCard from "./portraits/cards/isol.webp";
import seorinCard from "./portraits/cards/seorin.webp";

const modelPortraits = import.meta.glob<string>("./models3d/*.webp", {
  eager: true,
  query: "?url",
  import: "default",
});
const modelCards = cast3DIds.map((id) => ({
  id,
  ...cast3DProfiles[id],
  photo: Boolean(castMedia[id].portrait),
  image: castMedia[id].portrait ?? modelPortraits[`./models3d/${id}.webp`],
}));

const paintedCards = [
  {
    id: "isol",
    name: avatarNames.isol,
    role: "20대 대학생 새내기",
    image: isolCard,
    quote: "나무 그늘에서 잠깐 같이 쉴래요?",
  },
  {
    id: "seorin",
    name: avatarNames.seorin,
    role: "30대 직장인",
    image: seorinCard,
    quote: "만나서 반가워요.",
  },
  {
    id: "hana",
    name: avatarNames.hana,
    role: "17세 고등학생",
    image: hanaCard,
    quote: "오늘 하루 어땠어요?",
  },
] as const;

type Profile<Id> = {
  id: Id;
  name: string;
  role: string;
  image: string;
  photo?: boolean;
  quote: string;
};

function CardGroup<Id extends string>({
  format,
  profiles,
  selected,
  onSelect,
}: {
  format: "2D" | "3D";
  profiles: readonly Profile<Id>[];
  selected: Id | null;
  onSelect: (id: Id) => void;
}) {
  const heading = `cast-${format}-title`;
  const groupName =
    format === "3D" && cast3DIds.some((id) => castMedia[id].film)
      ? cast3DIds.every((id) => castMedia[id].film)
        ? "영상"
        : "3D · 영상"
      : format;
  return (
    <div className="studio-cast-group">
      <h2 id={heading}>{groupName} 캐릭터 선택</h2>
      <div
        className={format === "3D" ? "studio-cast cast-grid-3d" : "studio-cast"}
        role="group"
        aria-labelledby={heading}
      >
        {profiles.map(({ id, name, role, image, photo, quote }) => {
          const description = `studio-quote-${format}-${id}`;
          return (
            <button
              key={id}
              type="button"
              className="studio-cast-option"
              data-character={id}
              aria-label={`${name} ${role}`}
              aria-describedby={description}
              aria-controls="studio-preview"
              aria-pressed={id === selected}
              onClick={() => onSelect(id)}
            >
              <span
                className={
                  photo
                    ? "studio-cast-media studio-cast-media--photo"
                    : "studio-cast-media"
                }
                style={
                  photo ? { backgroundImage: `url("${image}")` } : undefined
                }
              >
                <img
                  src={image}
                  alt=""
                  width="640"
                  height={format === "3D" ? 512 : 640}
                />
                <span className="studio-cast-name">{name}</span>
                {id === selected && (
                  <span className="studio-cast-selected" aria-hidden="true">
                    ✓
                  </span>
                )}
              </span>
              <span className="studio-cast-details">
                <span className="studio-cast-role">{role}</span>
                <span className="studio-cast-quote" id={description}>
                  “{quote}”
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function StudioCastGallery({
  character,
  model,
  onSelect2D,
  onSelect3D,
}: {
  character: AvatarCharacter;
  model: Cast3DId | null;
  onSelect2D: (id: AvatarCharacter) => void;
  onSelect3D: (id: Cast3DId) => void;
}) {
  return (
    <div id="characters" className="studio-cast-gallery">
      <CardGroup
        format="3D"
        profiles={modelCards}
        selected={model}
        onSelect={onSelect3D}
      />
      <CardGroup
        format="2D"
        profiles={paintedCards}
        selected={model ? null : character}
        onSelect={onSelect2D}
      />
    </div>
  );
}
