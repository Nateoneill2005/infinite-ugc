/** Runtime white-label branding — custom domain, preview slug, or admin override. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { publicWhiteLabel, type PublicWhiteLabelConfig } from "@/lib/api";
import {
  applyWhiteLabelTheme,
  clearWhiteLabelTheme,
  resolveBrandAccent,
  resolveBrandName,
} from "@/lib/whiteLabelTheme";

type WhiteLabelContextValue = {
  config: PublicWhiteLabelConfig | null;
  loading: boolean;
  isBranded: boolean;
  brandName: string;
  brandAccent: string;
  refresh: () => Promise<void>;
};

const WhiteLabelContext = createContext<WhiteLabelContextValue>({
  config: null,
  loading: false,
  isBranded: false,
  brandName: resolveBrandName(null),
  brandAccent: resolveBrandAccent(null),
  refresh: async () => {},
});

const DEFAULT_HOSTS = new Set([
  "localhost",
  "127.0.0.1",
  "infiniteugc.io",
  "www.infiniteugc.io",
]);

function previewSlugFromPath(pathname: string): string | null {
  const m = pathname.match(/^\/preview\/whitelabel\/(\d+)/);
  return m ? m[1] : null;
}

export function WhiteLabelProvider({
  children,
  override,
}: {
  children: ReactNode;
  override?: PublicWhiteLabelConfig | null;
}) {
  const { pathname } = useLocation();
  const [searchParams] = useSearchParams();
  const [config, setConfig] = useState<PublicWhiteLabelConfig | null>(override ?? null);
  const [loading, setLoading] = useState(!override);

  const load = useCallback(async () => {
    if (override) {
      setConfig(override);
      setLoading(false);
      return;
    }

    const host = window.location.hostname.toLowerCase();
    const slugParam =
      searchParams.get("wl_preview") ||
      searchParams.get("slug") ||
      previewSlugFromPath(pathname);

    setLoading(true);
    try {
      let cfg: PublicWhiteLabelConfig | null = null;
      if (!DEFAULT_HOSTS.has(host)) {
        cfg = await publicWhiteLabel.byDomain(host);
      } else if (slugParam) {
        cfg = await publicWhiteLabel.bySlug(slugParam);
      }
      setConfig(cfg);
    } catch {
      setConfig(null);
    } finally {
      setLoading(false);
    }
  }, [override, pathname, searchParams]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    applyWhiteLabelTheme(config);
    return () => {
      if (!override) clearWhiteLabelTheme();
    };
  }, [config, override]);

  const value = useMemo(
    () => ({
      config,
      loading,
      isBranded: !!config,
      brandName: resolveBrandName(config),
      brandAccent: resolveBrandAccent(config),
      refresh: load,
    }),
    [config, loading, load],
  );

  return (
    <WhiteLabelContext.Provider value={value}>{children}</WhiteLabelContext.Provider>
  );
}

export function useWhiteLabel() {
  return useContext(WhiteLabelContext);
}
