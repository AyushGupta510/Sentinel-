import React, { useEffect } from "react";
import { motion } from "framer-motion";
import { ArrowUpRight, Check, X } from "lucide-react";
import { type BubbleItem } from "../lib/notificationController";
import { UNIVERSE_COLORS } from "../lib/universe";

const SEVERITY_ACCENTS: Record<string, string> = {
  critical: UNIVERSE_COLORS.coralPink,
  warning: UNIVERSE_COLORS.sunsetOrange,
  success: UNIVERSE_COLORS.softMint,
  info: UNIVERSE_COLORS.electricCyan,
};

interface SpeechBubbleProps {
  item: BubbleItem;
  queuedCount: number;
  onDismiss: (userInitiated: boolean) => void;
  onAcknowledge?: (item: BubbleItem) => void;
  onOpenLink: (link: string) => void;
}

export function SpeechBubble({
  item,
  queuedCount,
  onDismiss,
  onAcknowledge,
  onOpenLink,
}: SpeechBubbleProps) {
  const accent = SEVERITY_ACCENTS[item.severity] ?? UNIVERSE_COLORS.electricCyan;

  useEffect(() => {
    if (item.persistent || item.durationMs <= 0) return;
    const timer = window.setTimeout(() => onDismiss(false), item.durationMs);
    return () => window.clearTimeout(timer);
  }, [item, onDismiss]);

  const handleAck = () => {
    if (onAcknowledge) {
      onAcknowledge(item);
    } else {
      onDismiss(true);
    }
  };

  return (
    <motion.div
      role={item.persistent ? "alertdialog" : "status"}
      aria-live={item.persistent ? "assertive" : "polite"}
      className="speech-bubble"
      style={
        {
          borderColor: accent,
          "--bubble-accent": accent,
        } as React.CSSProperties
      }
      initial={{ opacity: 0, y: 8, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 6, scale: 0.96 }}
      transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="bubble-header">
        <span className="bubble-tag" style={{ color: accent }}>
          {item.severityLabel}
        </span>
        {queuedCount > 0 && <span className="bubble-queue">+{queuedCount} queued</span>}
        <button
          type="button"
          className="bubble-close"
          aria-label="Dismiss notification"
          onClick={() => onDismiss(true)}
        >
          <X size={13} />
        </button>
      </div>

      <div className="bubble-title">{item.title}</div>
      {item.body && <div className="bubble-body">{item.body}</div>}

      {(item.link || item.persistent) && (
        <div className="bubble-footer">
          {item.link && (
            <button type="button" className="su-btn" onClick={() => onOpenLink(item.link)}>
              Open <ArrowUpRight size={11} />
            </button>
          )}
          <span style={{ flex: 1 }} />
          {item.persistent && (
            <button type="button" className="su-btn danger" onClick={handleAck}>
              <Check size={10} /> Acknowledge
            </button>
          )}
        </div>
      )}

      <span className="speech-pointer" aria-hidden="true" />
    </motion.div>
  );
}
