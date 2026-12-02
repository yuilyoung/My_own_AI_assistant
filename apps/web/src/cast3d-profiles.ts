import type { Cast3DId } from "./CastModel3D";

export const cast3DProfiles = {
  hana: {
    name: "하나",
    role: "10대 · 고등학생",
    quote: "오늘 어떤 책 읽었어?",
    adult: false,
  },
  isol: {
    name: "이솔",
    role: "20대 · 대학생",
    quote: "수업 끝나고 산책할래요?",
    adult: true,
  },
  seorin: {
    name: "서린",
    role: "30대 · 직장인",
    quote: "오늘 하루는 어땠어요?",
    adult: true,
  },
  doyun: {
    name: "도윤",
    role: "10대 · 고등학생",
    quote: "같이 문제 풀어 볼까?",
    adult: false,
  },
  jihu: {
    name: "지후",
    role: "20대 · 대학생",
    quote: "요즘 어떤 음악 들어요?",
    adult: true,
  },
  hyeonu: {
    name: "현우",
    role: "30대 · 직장인",
    quote: "잠깐 커피 한잔할까요?",
    adult: true,
  },
} satisfies Record<
  Cast3DId,
  { name: string; role: string; quote: string; adult: boolean }
>;

export const cast3DIds = Object.keys(cast3DProfiles) as Cast3DId[];
