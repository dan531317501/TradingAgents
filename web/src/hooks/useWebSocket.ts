import { useEffect, useRef } from "react";
import { AnalysisWebSocket } from "@/api/websocket";
import { useAnalysisStore } from "@/stores/analysisStore";

export function useAnalysisWebSocket(analysisId: string | null) {
  const wsRef = useRef<AnalysisWebSocket | null>(null);
  const handleWSMessage = useAnalysisStore((s) => s.handleWSMessage);

  useEffect(() => {
    if (!analysisId) return;

    const ws = new AnalysisWebSocket(analysisId);
    wsRef.current = ws;
    ws.onMessage(handleWSMessage);
    ws.connect();

    return () => {
      ws.disconnect();
      wsRef.current = null;
    };
  }, [analysisId, handleWSMessage]);

  return wsRef;
}
