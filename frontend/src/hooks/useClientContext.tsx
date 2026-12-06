/** Global brand workspace context — optional filter from TopBar; undefined = all brands / personal. */
import { createContext, useContext, useState, useEffect, useCallback, type ReactNode } from "react";
import { clients, type ClientWorkspace } from "@/lib/api";
import { useAuth } from "./useAuth";

interface ClientContextValue {
  clientId: number | undefined;
  setClientId: (id: number | undefined) => void;
  clientList: ClientWorkspace[];
  refreshClients: () => Promise<void>;
}

const Ctx = createContext<ClientContextValue>({
  clientId: undefined,
  setClientId: () => {},
  clientList: [],
  refreshClients: async () => {},
});

export function ClientProvider({ children }: { children: ReactNode }) {
  const { user, loading: authLoading } = useAuth();
  const [clientId, setClientId] = useState<number | undefined>(undefined);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);

  const refreshClients = useCallback(async () => {
    try {
      const list = await clients.list();
      setClientList(list);
    } catch {
      // silently fail — clients may not be configured yet
    }
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      setClientList([]);
      return;
    }
    refreshClients();
  }, [refreshClients, user, authLoading]);

  return (
    <Ctx.Provider value={{ clientId, setClientId, clientList, refreshClients }}>
      {children}
    </Ctx.Provider>
  );
}

export function useClientContext() {
  return useContext(Ctx);
}
