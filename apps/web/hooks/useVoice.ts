"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export function useVoiceOrdering(onTranscript: (text: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    setSupported(Boolean(SpeechRec));
  }, []);

  const startListening = useCallback(() => {
    if (typeof window === "undefined") return;
    setVoiceError(null);
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceError("Voice input is not supported in this browser. Please type your order instead.");
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onstart = () => setListening(true);
      rec.onend = () => setListening(false);
      rec.onerror = (e: any) => {
        setListening(false);
        if (e.error === "not-allowed") {
          setVoiceError("Microphone permission denied. Please allow mic access or use text input.");
        } else {
          setVoiceError(`Voice error: ${e.error}. You can continue with text.`);
        }
      };
      rec.onresult = (event: any) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim();
        if (transcript) onTranscript(transcript);
      };
      recognitionRef.current = rec;
      rec.start();
    } catch {
      setListening(false);
      setVoiceError("Could not start microphone.");
    }
  }, [onTranscript]);

  const stopListening = useCallback(() => {
    recognitionRef.current?.stop?.();
    setListening(false);
  }, []);

  const speak = useCallback(
    (text: string) => {
      if (!speakEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
      window.speechSynthesis.cancel();
      const plain = text.replace(/```[\s\S]*?```/g, "Order preview ready for confirmation.").replace(/[*_`#]/g, "").slice(0, 320);
      const utter = new SpeechSynthesisUtterance(plain);
      utter.lang = "en-IN";
      utter.rate = 1.03;
      window.speechSynthesis.speak(utter);
    },
    [speakEnabled]
  );

  return { supported, listening, speakEnabled, setSpeakEnabled, voiceError, startListening, stopListening, speak };
}
