import { useEffect, useRef, useState } from "react";
import { Camera, Flashlight, Grid3X3, X } from "lucide-react";
import { useTranslation } from "react-i18next";

interface Props {
  onCapture: (file: File) => void;
  onClose: () => void;
}

export function CameraCapture({ onCapture, onClose }: Props) {
  const { t } = useTranslation();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [torchOn, setTorchOn] = useState(false);
  const [torchSupported, setTorchSupported] = useState(false);
  const [showGrid, setShowGrid] = useState(true);
  const [focusHint, setFocusHint] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    navigator.mediaDevices
      ?.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false
      })
      .then((stream) => {
        if (!active) {
          stream.getTracks().forEach((tr) => tr.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) videoRef.current.srcObject = stream;
        const track = stream.getVideoTracks()[0];
        const caps = (track?.getCapabilities?.() || {}) as Record<string, unknown>;
        if ("torch" in caps) setTorchSupported(true);
      })
      .catch(() => {
        setError("Camera access unavailable. Please choose a prescription photo instead.");
      });

    return () => {
      active = false;
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  const toggleTorch = async () => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    const next = !torchOn;
    try {
      await track.applyConstraints({ advanced: [{ torch: next } as any] });
      setTorchOn(next);
    } catch {
      // torch constraint unsupported
    }
  };

  const handleCapture = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        onCapture(new File([blob], `rx-${Date.now()}.png`, { type: "image/png" }));
      },
      "image/png",
      0.95
    );
  };

  return (
    <div className="fixed inset-0 z-50 bg-black flex flex-col justify-between">
      <div className="p-4 flex items-center justify-between text-white">
        <button type="button" onClick={onClose} aria-label={t("common.cancel")} className="touch-target p-2">
          <X className="w-6 h-6" />
        </button>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setShowGrid((v) => !v)}
            aria-label="Toggle framing grid"
            className="touch-target p-2 rounded-xl bg-white/15"
          >
            <Grid3X3 className="w-5 h-5" />
          </button>
          {torchSupported && (
            <button
              type="button"
              onClick={toggleTorch}
              aria-label="Toggle flash torch"
              className={`touch-target p-2 rounded-xl ${torchOn ? "bg-amber-500 text-black" : "bg-white/15"}`}
            >
              <Flashlight className="w-5 h-5" />
            </button>
          )}
        </div>
      </div>

      <div
        className="relative flex-1 flex items-center justify-center overflow-hidden"
        onClick={() => {
          setFocusHint(true);
          setTimeout(() => setFocusHint(false), 900);
        }}
      >
        {error ? (
          <p className="text-white px-6 text-center">{error}</p>
        ) : (
          <video ref={videoRef} autoPlay playsInline muted className="max-h-full max-w-full object-contain" />
        )}
        {showGrid && !error && (
          <div className="pointer-events-none absolute inset-6 border-2 border-teal-400/70 rounded-2xl grid grid-cols-3 grid-rows-3">
            {Array.from({ length: 9 }).map((_, idx) => (
              <div key={idx} className="border border-white/20" />
            ))}
          </div>
        )}
        {focusHint && (
          <div className="pointer-events-none absolute px-3 py-1 rounded-full bg-black/70 text-white text-xs">
            Hold steady &amp; align text inside grid
          </div>
        )}
      </div>

      <div className="p-6 flex justify-center bg-black/80">
        <button
          type="button"
          onClick={handleCapture}
          disabled={Boolean(error)}
          className="touch-target px-8 py-4 rounded-full bg-teal-600 text-white font-bold inline-flex items-center gap-2 text-lg"
        >
          <Camera className="w-6 h-6" />
          <span>{t("scan.capture")}</span>
        </button>
      </div>
    </div>
  );
}
