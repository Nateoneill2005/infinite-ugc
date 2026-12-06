/** Optional UGC Studio state for global Operator popup context. */
import { createContext, useContext, useState, useCallback, type ReactNode } from "react";
import type { OperatorUgcContext } from "@/lib/api";

type OperatorStudioContextValue = {
  studioPatch: Partial<OperatorUgcContext>;
  setStudioPatch: (patch: Partial<OperatorUgcContext>) => void;
  clearStudioPatch: () => void;
};

const Ctx = createContext<OperatorStudioContextValue>({
  studioPatch: {},
  setStudioPatch: () => {},
  clearStudioPatch: () => {},
});

export function OperatorStudioProvider({ children }: { children: ReactNode }) {
  const [studioPatch, setPatch] = useState<Partial<OperatorUgcContext>>({});

  const setStudioPatch = useCallback((patch: Partial<OperatorUgcContext>) => {
    setPatch((prev) => ({ ...prev, ...patch }));
  }, []);

  const clearStudioPatch = useCallback(() => setPatch({}), []);

  return (
    <Ctx.Provider value={{ studioPatch, setStudioPatch, clearStudioPatch }}>
      {children}
    </Ctx.Provider>
  );
}

export function useOperatorStudioContext() {
  return useContext(Ctx);
}
