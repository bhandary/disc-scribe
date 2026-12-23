"use client";

import { useState, useEffect, useRef, type Dispatch, type SetStateAction } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Loader2, ExternalLink, RefreshCw, Disc3 } from "lucide-react";
import { CD, api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import ReactMarkdown from "react-markdown";

interface DigitalBookletDrawerProps {
  cd: CD | null;
  isOpen: boolean;
  onClose: () => void;
}

interface EnrichmentState {
  status: "idle" | "planning" | "searching" | "synthesizing" | "complete" | "error";
  message: string;
  content: string;
  sources: Array<{ title: string; url: string }>;
}

const idleEnrichmentState: EnrichmentState = {
  status: "idle",
  message: "",
  content: "",
  sources: [],
};

function readField(data: unknown, key: string): unknown {
  if (typeof data !== "object" || data === null) return undefined;
  return (data as Record<string, unknown>)[key];
}

function readString(data: unknown, key: string): string | undefined {
  const value = readField(data, key);
  return typeof value === "string" ? value : undefined;
}

function readSources(data: unknown): Array<{ title: string; url: string }> {
  const value = readField(data, "sources");
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is { title: string; url: string } => {
    if (typeof item !== "object" || item === null) return false;
    const source = item as Record<string, unknown>;
    return typeof source.title === "string" && typeof source.url === "string";
  });
}

function cachedEnrichmentState(cd: CD): EnrichmentState {
  return {
    status: "complete",
    message: "Cached liner notes",
    content: cd.ai_summary || "",
    sources: cd.ai_sources || [],
  };
}

function applyEnrichmentEvent(
  event: string,
  data: unknown,
  setEnrichmentState: Dispatch<SetStateAction<EnrichmentState>>,
) {
  if (event === "plan") {
    const status = readField(data, "status");
    const queries = readField(data, "queries");
    setEnrichmentState((prev) => ({
      ...prev,
      status: "planning",
      message:
        (typeof status === "string" && status) ||
        `Planning: ${Array.isArray(queries) ? queries.join(", ") : queries}`,
    }));
  } else if (event === "tool_call") {
    setEnrichmentState((prev) => ({
      ...prev,
      status: "searching",
      message: `Searching: ${readField(data, "query")}`,
    }));
  } else if (event === "token") {
    const content = readField(data, "content");
    setEnrichmentState((prev) => ({
      ...prev,
      status: "synthesizing",
      message: "Generating Digital Liner Notes...",
      content: prev.content + (typeof content === "string" ? content : ""),
    }));
  } else if (event === "complete") {
    setEnrichmentState({
      status: "complete",
      message: "Enrichment complete!",
      content: readString(data, "summary") || "",
      sources: readSources(data),
    });
  } else if (event === "error") {
    setEnrichmentState((prev) => ({
      ...prev,
      status: "error",
      message: readString(data, "message") || "Enrichment failed",
    }));
  }
}

export function DigitalBookletDrawer({ cd, isOpen, onClose }: DigitalBookletDrawerProps) {
  const [enrichmentState, setEnrichmentState] = useState<EnrichmentState>(idleEnrichmentState);
  const sessionKey = isOpen && cd ? cd.id : "";
  const [activeSessionKey, setActiveSessionKey] = useState(sessionKey);

  if (sessionKey !== activeSessionKey) {
    setActiveSessionKey(sessionKey);
    setEnrichmentState(idleEnrichmentState);
  }

  const streamAbort = useRef<AbortController | null>(null);
  const cdId = cd?.id ?? null;
  const cdHasSummary = Boolean(cd?.ai_summary);

  const startEnrichment = (cdId: string) => {
    streamAbort.current?.abort();
    const controller = new AbortController();
    streamAbort.current = controller;
    setEnrichmentState({
      status: "planning",
      message: "Initializing Deep Agent...",
      content: "",
      sources: [],
    });

    api.streamEnrichment(
      cdId,
      (event, data) => applyEnrichmentEvent(event, data, setEnrichmentState),
      controller.signal,
    ).catch((error: Error) => {
      if (controller.signal.aborted) return;
      setEnrichmentState((prev) => ({
        ...prev,
        status: "error",
        message: error.message || "Connection error",
      }));
    });
  };

  useEffect(() => {
    if (!cdId || !isOpen || cdHasSummary) {
      return () => streamAbort.current?.abort();
    }

    streamAbort.current?.abort();
    const controller = new AbortController();
    streamAbort.current = controller;

    api.streamEnrichment(
      cdId,
      (event, data) => applyEnrichmentEvent(event, data, setEnrichmentState),
      controller.signal,
    ).catch((error: Error) => {
      if (controller.signal.aborted) return;
      setEnrichmentState((prev) => ({
        ...prev,
        status: "error",
        message: error.message || "Connection error",
      }));
    });

    return () => streamAbort.current?.abort();
  }, [cdId, isOpen, cdHasSummary]);

  if (!cd) return null;

  const displayState =
    enrichmentState.status === "idle" && isOpen
      ? cd.ai_summary
        ? cachedEnrichmentState(cd)
        : {
            status: "planning" as const,
            message: "Initializing Deep Agent...",
            content: "",
            sources: [],
          }
      : enrichmentState;

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Overlay */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40"
          />

          {/* Drawer */}
          <motion.div
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", damping: 30, stiffness: 300 }}
            className="fixed right-0 top-0 h-full w-full md:w-2/3 lg:w-1/2 glass border-l border-white/10 z-50 overflow-y-auto"
          >
            <div className="p-6 space-y-6">
              {/* Header */}
              <div className="flex items-start justify-between">
                <div className="flex gap-4">
                  {cd.cover_art_url ? (
                    <img
                      src={cd.cover_art_url}
                      alt={cd.album_name}
                      className="w-20 h-20 rounded-lg object-cover"
                    />
                  ) : (
                    <div className="w-20 h-20 rounded-lg bg-zinc-800 flex items-center justify-center">
                      <Disc3 className="w-8 h-8 text-vinyl-gold/20" />
                    </div>
                  )}
                  <div>
                    <h2 className="text-2xl font-bold">{cd.album_name}</h2>
                    <p className="text-muted-foreground">{cd.artist}</p>
                    {cd.lyricist && (
                      <p className="text-sm text-vinyl-silver">Lyrics by {cd.lyricist}</p>
                    )}
                  </div>
                </div>
                <Button variant="ghost" size="icon" onClick={onClose}>
                  <X className="w-5 h-5" />
                </Button>
              </div>

              {/* Activity Stepper */}
              {displayState.status !== "complete" && displayState.status !== "idle" && (
                <div className="glass border border-white/10 rounded-lg p-4">
                  <div className="flex items-center gap-3">
                    {displayState.status === "error" ? (
                      <div className="w-8 h-8 rounded-full bg-red-500/20 flex items-center justify-center">
                        <X className="w-4 h-4 text-red-500" />
                      </div>
                    ) : (
                      <Loader2 className="w-8 h-8 animate-spin text-vinyl-gold" />
                    )}
                    <div>
                      <p className="font-medium">
                        {displayState.status === "planning" && "Planning research..."}
                        {displayState.status === "searching" && "Searching knowledge base..."}
                        {displayState.status === "synthesizing" && "Synthesizing insights..."}
                        {displayState.status === "error" && "Enrichment failed"}
                      </p>
                      <p className="text-sm text-muted-foreground">{displayState.message}</p>
                    </div>
                  </div>
                </div>
              )}

              {/* Content */}
              {displayState.content && (
                <div className="prose prose-invert prose-amber max-w-none">
                  <ReactMarkdown>{displayState.content}</ReactMarkdown>
                </div>
              )}

              {/* Sources */}
              {displayState.sources.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">
                    Verified Sources
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {displayState.sources.map((source, idx) => (
                      <a
                        key={idx}
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-white/5 hover:bg-white/10 border border-white/10 rounded-full text-xs transition-colors"
                      >
                        <span className="truncate max-w-[200px]">{source.title}</span>
                        <ExternalLink className="w-3 h-3 flex-shrink-0" />
                      </a>
                    ))}
                  </div>
                </div>
              )}

              {/* Regenerate button */}
              {displayState.status === "complete" && (
                <Button
                  onClick={() => startEnrichment(cd.id)}
                  variant="secondary"
                  className="w-full"
                >
                  <RefreshCw className="w-4 h-4 mr-2" />
                  Regenerate Insights
                </Button>
              )}
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
