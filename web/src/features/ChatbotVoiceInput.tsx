import { useEffect, useRef, useState, type ReactNode } from "react";
import { Mic, Square } from "lucide-react";

type SpeechResult = { isFinal: boolean; 0: { transcript: string } };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: { resultIndex: number; results: ArrayLike<SpeechResult> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const RECOGNITION_ERRORS: Record<string, string> = {
  "not-allowed": "브라우저에서 마이크 사용을 허용해 주세요.",
  "service-not-allowed": "브라우저 설정에서 음성인식 사용을 확인해 주세요.",
  "audio-capture": "마이크가 연결되어 있는지 확인해 주세요.",
  "language-not-supported": "이 브라우저에서는 한국어 음성을 인식할 수 없어요.",
  "no-speech": "음성이 들리지 않았어요. 다시 말해 주세요.",
  network: "음성인식 서비스에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.",
};

export default function ChatbotVoiceInput({
  onText,
  disabled,
  children,
}: {
  onText(text: string): void;
  disabled: boolean;
  children: ReactNode;
}) {
  const speechWindow = window as SpeechWindow;
  const SpeechRecognition = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
  const recognitionRef = useRef<Recognition | null>(null);
  const [phase, setPhase] = useState<"idle" | "listening" | "finishing">("idle");
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    if (disabled) {
      setPhase("idle");
      setFeedback("");
    }
    return () => {
      const active = recognitionRef.current;
      recognitionRef.current = null;
      active?.abort();
    };
  }, [disabled]);

  function toggleRecognition() {
    const active = recognitionRef.current;
    if (active) {
      setPhase("finishing");
      active.stop();
      return;
    }
    if (!SpeechRecognition) return;

    const recognition = new SpeechRecognition();
    recognition.lang = "ko-KR";
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = ({ resultIndex, results }) => {
      if (recognitionRef.current !== recognition) return;
      const text = Array.from(results).slice(resultIndex)
        .filter((result) => result.isFinal)
        .map((result) => result[0].transcript.trim())
        .filter(Boolean)
        .join(" ");
      if (text) onText(text);
    };
    recognition.onerror = ({ error }) => {
      if (recognitionRef.current !== recognition) return;
      recognitionRef.current = null;
      setPhase("idle");
      setFeedback(RECOGNITION_ERRORS[error] || "음성을 인식하지 못했어요. 다시 시도해 주세요.");
    };
    recognition.onend = () => {
      if (recognitionRef.current !== recognition) return;
      recognitionRef.current = null;
      setPhase("idle");
    };
    recognitionRef.current = recognition;
    setFeedback("");
    setPhase("listening");
    try {
      recognition.start();
    } catch {
      recognitionRef.current = null;
      setPhase("idle");
      setFeedback("음성 입력을 시작하지 못했어요. 브라우저의 마이크 설정을 확인해 주세요.");
    }
  }

  const buttonLabel = phase === "idle" ? "말로 질문하기" : "음성 입력 중지";
  const status = phase === "listening" ? "듣고 있어요…" : phase === "finishing" ? "음성을 변환하고 있어요…" : feedback;
  return (
    <>
      {(!SpeechRecognition || status) && (
        <p className="chatbotVoiceStatus" role="status">
          {SpeechRecognition ? status : "이 브라우저에서는 음성 입력을 사용할 수 없어요."}
        </p>
      )}
      {children}
      <button
        type="button"
        className="chatbotVoiceToggle"
        aria-label={buttonLabel}
        disabled={disabled || !SpeechRecognition || phase === "finishing"}
        onClick={toggleRecognition}
      >
        {phase === "idle" ? <Mic size={18} aria-hidden="true" /> : <Square size={18} aria-hidden="true" />}
      </button>
    </>
  );
}
