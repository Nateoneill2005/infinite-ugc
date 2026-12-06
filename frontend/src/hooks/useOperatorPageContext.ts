/** Page context for global Operator — route, client, optional studio patch. */
import { useMemo } from "react";
import { useLocation } from "react-router-dom";
import { useClientContext } from "@/hooks/useClientContext";
import { useOperatorStudioContext } from "@/hooks/OperatorStudioContext";
import type { OperatorUgcContext } from "@/lib/api";

export function useOperatorPageContext(): OperatorUgcContext {
  const { pathname } = useLocation();
  const { clientId } = useClientContext();
  const { studioPatch } = useOperatorStudioContext();

  return useMemo(() => {
    const base: OperatorUgcContext = {
      route: pathname,
      client_id: clientId,
      studio: pathname.startsWith("/studio") ? "ugc" : undefined,
    };
    if (pathname.startsWith("/studio")) {
      base.studio_mode = studioPatch.studio_mode ?? "ask";
    }
    return { ...base, ...studioPatch };
  }, [pathname, clientId, studioPatch]);
}
