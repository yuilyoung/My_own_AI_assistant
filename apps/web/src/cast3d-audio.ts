import hanaGreeting from "./audio/hana-greeting.mp3";
import hanaIntro from "./audio/hana-intro.mp3";
import hanaDialogue from "./audio3d/hana-dialogue.mp3";
import isolGreeting from "./audio/isol-greeting.mp3";
import isolIntro from "./audio/isol-intro.mp3";
import isolDialogue from "./audio3d/isol-dialogue.mp3";
import seorinGreeting from "./audio/seorin-greeting.mp3";
import seorinIntro from "./audio/seorin-intro.mp3";
import seorinDialogue from "./audio3d/seorin-dialogue.mp3";
import doyunGreeting from "./audio3d/doyun-greeting.mp3";
import doyunIntro from "./audio3d/doyun-intro.mp3";
import doyunDialogue from "./audio3d/doyun-dialogue.mp3";
import jihuGreeting from "./audio3d/jihu-greeting.mp3";
import jihuIntro from "./audio3d/jihu-intro.mp3";
import jihuDialogue from "./audio3d/jihu-dialogue.mp3";
import hyeonuGreeting from "./audio3d/hyeonu-greeting.mp3";
import hyeonuIntro from "./audio3d/hyeonu-intro.mp3";
import hyeonuDialogue from "./audio3d/hyeonu-dialogue.mp3";

export const cast3dAudio = {
  hana: {
    greeting: {
      url: hanaGreeting,
      text: "안녕하세요. 하나예요. 마침 학교 끝나고 쉬려던 참이에요. 오늘 하루 어땠어요? 저랑 잠깐 얘기해요.",
    },
    intro: {
      url: hanaIntro,
      text: "저는 고등학생 하나예요. 추리 소설 진짜 좋아해요. 책을 읽다가 단서가 나오면 누가 범인일까 생각하는 게 제일 재밌어요.",
    },
    dialogue: {
      url: hanaDialogue,
      text: "오늘 어떤 책 읽었어? 나는 마지막 장에서 범인이 바뀌는 추리 소설을 읽었어.",
    },
  },
  isol: {
    greeting: {
      url: isolGreeting,
      text: "안녕하세요! 저는 이솔이라고 해요. 오늘 수업이 일찍 끝났어요. 저기 나무 그늘에서 잠깐 같이 쉴래요?",
    },
    intro: {
      url: isolIntro,
      text: "이솔이라고 해요! 이번에 대학에 들어왔어요. 수업 사이에 예쁜 풍경이 보이면 작은 노트에 그려요.",
    },
    dialogue: {
      url: isolDialogue,
      text: "수업 끝나고 산책할래요? 노을이 예쁜 길을 하나 찾았거든요.",
    },
  },
  seorin: {
    greeting: {
      url: seorinGreeting,
      text: "안녕하세요. 서린입니다. 만나서 반가워요. 오늘 가장 먼저 하고 싶은 일부터 들려주시겠어요?",
    },
    intro: {
      url: seorinIntro,
      text: "저는 서린입니다. 회사에서는 프로젝트 일정을 맡고 있어요. 복잡한 일도 차근차근 정리하는 걸 좋아해요.",
    },
    dialogue: {
      url: seorinDialogue,
      text: "오늘 하루는 어땠어요? 저는 점심시간에 산책을 해서 기분이 한결 가벼워졌어요.",
    },
  },
  doyun: {
    greeting: {
      url: doyunGreeting,
      text: "안녕! 난 도윤이야. 도서관에서 만나니까 반갑다.",
    },
    intro: {
      url: doyunIntro,
      text: "나는 고등학생 도윤이야. 어려운 수학 문제를 친구들이랑 같이 풀 때가 제일 재미있어.",
    },
    dialogue: {
      url: doyunDialogue,
      text: "같이 문제 풀어 볼까? 나는 그림부터 그려 보면 답이 잘 보이더라.",
    },
  },
  jihu: {
    greeting: {
      url: jihuGreeting,
      text: "안녕하세요, 지후예요. 오늘은 어떤 음악이 듣고 싶어요?",
    },
    intro: {
      url: jihuIntro,
      text: "저는 대학생 지후예요. 학교 밴드에서 기타를 치고, 주말에는 친구들과 공연을 보러 가요.",
    },
    dialogue: {
      url: jihuDialogue,
      text: "요즘 어떤 음악 들어요? 저는 기타 소리가 따뜻한 노래를 자주 들어요.",
    },
  },
  hyeonu: {
    greeting: {
      url: hyeonuGreeting,
      text: "반가워요. 현우입니다. 갓 내린 커피 향이 참 좋네요.",
    },
    intro: {
      url: hyeonuIntro,
      text: "저는 현우입니다. 회사에서 공간을 설계해요. 쉬는 날에는 작은 카페를 찾아다녀요.",
    },
    dialogue: {
      url: hyeonuDialogue,
      text: "잠깐 커피 한잔할까요? 저는 햇빛이 드는 창가 자리를 좋아해요.",
    },
  },
} as const;

export type Cast3DVoice = keyof typeof cast3dAudio;
export type Cast3DSample = keyof (typeof cast3dAudio)["hana"];
