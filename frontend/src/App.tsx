import { Routes, Route } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import Generate from "./pages/Generate";
import Episodes from "./pages/Episodes";
import EpisodeDetail from "./pages/EpisodeDetail";
import Characters from "./pages/Characters";
import SettingsPage from "./pages/Settings";
import Workflows from "./pages/Workflows";
import BrandKitPage from "./pages/BrandKit";
import PromptsKB from "./pages/PromptsKB";
import ComposerPage from "./pages/Composer";
import SeriesPage from "./pages/Series";
import LibraryPage from "./pages/Library";
import SequencesPage from "./pages/Sequences";
import AnglesPage from "./pages/Angles";
import CaptionStylesPage from "./pages/CaptionStyles";
import ClientsPage from "./pages/Clients";
import HookGeneratorPage from "./pages/HookGenerator";
import AdCreativesPage from "./pages/AdCreatives";
import PerformancePage from "./pages/Performance";
import UrlToAdPage from "./pages/UrlToAd";
import VideoEditorPage from "./pages/VideoEditor";
import ExportPage from "./pages/ExportPage";
import TeamApprovalsPage from "./pages/TeamApprovals";
import ProductInteractionsPage from "./pages/ProductInteractions";
import CompetitorAdsPage from "./pages/CompetitorAds";
import WhiteLabelPage from "./pages/WhiteLabel";
import DubbingPage from "./pages/Dubbing";
import PipelineBuilderPage from "./pages/PipelineBuilder";
import UGCStudioPage from "./pages/UGCStudio";
import AvatarMarketplacePage from "./pages/AvatarMarketplace";
import ContentLibraryPage from "./pages/ContentLibrary";
import AnalyticsPage from "./pages/Analytics";
import LoginPage from "./pages/Login";
import LandingPage from "./pages/Landing";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { CommandPalette } from "./components/CommandPalette";
import { QueueDrawer } from "./components/QueueDrawer";
import { ToastViewport } from "./components/ui";
import { useAnalytics } from "./hooks/useAnalytics";
import { AuthContext, useAuthProvider, useAuth } from "./hooks/useAuth";

function AnalyticsTracker() {
  useAnalytics();
  return null;
}

function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-zinc-950">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-600 border-t-[#667eea]" />
      </div>
    );
  }

  if (!user) {
    const isLoginRoute = window.location.pathname === "/login";
    return isLoginRoute ? <LoginPage /> : <LandingPage />;
  }

  return <>{children}</>;
}

function AppShell() {
  return (
    <AuthGate>
      <div className="flex h-screen overflow-hidden">
        <Sidebar />
        <div className="flex-1 flex flex-col overflow-hidden">
          <TopBar />
          <Routes>
            <Route path="/compose" element={
              <main className="flex-1 overflow-hidden">
                <ComposerPage />
              </main>
            } />
            <Route path="/pipeline" element={
              <main className="flex-1 overflow-hidden">
                <PipelineBuilderPage />
              </main>
            } />
            <Route path="/studio" element={
              <main className="flex-1 overflow-hidden">
                <UGCStudioPage />
              </main>
            } />
            <Route path="/avatars" element={
              <main className="flex-1 overflow-hidden">
                <AvatarMarketplacePage />
              </main>
            } />
            <Route path="/content-library" element={
              <main className="flex-1 overflow-hidden">
                <ContentLibraryPage />
              </main>
            } />
            <Route path="*" element={
              <main className="flex-1 overflow-y-auto pb-20">
                <Routes>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/generate" element={<Generate />} />
                  <Route path="/episodes" element={<Episodes />} />
                  <Route path="/episodes/:id" element={<EpisodeDetail />} />
                  <Route path="/characters" element={<Characters />} />
                  <Route path="/library" element={<LibraryPage />} />
                  <Route path="/sequences" element={<SequencesPage />} />
                  <Route path="/angles" element={<AnglesPage />} />
                  <Route path="/captions" element={<CaptionStylesPage />} />
                  <Route path="/clients" element={<ClientsPage />} />
                  <Route path="/hooks" element={<HookGeneratorPage />} />
                  <Route path="/ad-creatives" element={<AdCreativesPage />} />
                  <Route path="/performance" element={<PerformancePage />} />
                  <Route path="/url-to-ad" element={<UrlToAdPage />} />
                  <Route path="/editor" element={<VideoEditorPage />} />
                  <Route path="/export" element={<ExportPage />} />
                  <Route path="/team" element={<TeamApprovalsPage />} />
                  <Route path="/product-interactions" element={<ProductInteractionsPage />} />
                  <Route path="/competitor-ads" element={<CompetitorAdsPage />} />
                  <Route path="/white-label" element={<WhiteLabelPage />} />
                  <Route path="/dubbing" element={<DubbingPage />} />
                  <Route path="/analytics" element={<AnalyticsPage />} />
                  <Route path="/series" element={<SeriesPage />} />
                  <Route path="/workflows" element={<Workflows />} />
                  <Route path="/workflows/:id" element={<Workflows />} />
                  <Route path="/brand" element={<BrandKitPage />} />
                  <Route path="/prompts" element={<PromptsKB />} />
                  <Route path="/settings" element={<SettingsPage />} />
                </Routes>
              </main>
            } />
          </Routes>
        </div>
        <AnalyticsTracker />
        <CommandPalette />
        <QueueDrawer />
        <ToastViewport />
      </div>
    </AuthGate>
  );
}

export default function App() {
  const authValue = useAuthProvider();
  return (
    <AuthContext.Provider value={authValue}>
      <AppShell />
    </AuthContext.Provider>
  );
}
