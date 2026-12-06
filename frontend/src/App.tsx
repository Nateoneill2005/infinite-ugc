import { Routes, Route, Navigate } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import Generate from "./pages/Generate";
import AIDrama from "./pages/AIDrama";
import Episodes from "./pages/Episodes";
import EpisodeDetail from "./pages/EpisodeDetail";
import SettingsPage from "./pages/Settings";
import Workflows from "./pages/Workflows";
import BrandKitPage from "./pages/BrandKit";
import PromptsKB from "./pages/PromptsKB";
import LibraryPage from "./pages/Library";
import SequencesPage from "./pages/Sequences";
import AnglesPage from "./pages/Angles";
import CaptionStylesPage from "./pages/CaptionStyles";
import ClientsPage from "./pages/Clients";
import HookGeneratorPage from "./pages/HookGenerator";
import AdCreativesPage from "./pages/AdCreatives";
import PerformancePage from "./pages/Performance";
import WinningAdsPage from "./pages/WinningAds";
import UrlToAdPage from "./pages/UrlToAd";
import CloneReelPage from "./pages/CloneReel";
import SlideshowPage from "./pages/Slideshow";
import VideoEditorPage from "./pages/VideoEditor";
import ExportPage from "./pages/ExportPage";
import TeamApprovalsPage from "./pages/TeamApprovals";
import PublishQueuePage from "./pages/PublishQueue";
import ProductInteractionsPage from "./pages/ProductInteractions";
import CompetitorAdsPage from "./pages/CompetitorAds";
import ContentScraperPage from "./pages/ContentScraper";
import ContentAnalystPage from "./pages/ContentAnalyst";
import WhiteLabelPage from "./pages/WhiteLabel";
import DubbingPage from "./pages/Dubbing";
import PipelineBuilderPage from "./pages/PipelineBuilder";
import UGCStudioPage from "./pages/UGCStudio";
import BrollDashboard from "./pages/broll/BrollDashboard";
import BrollStudio from "./pages/broll/BrollStudio";
import BrollStudioEditor from "./pages/broll/BrollStudioEditor";
import BrollAvatarEditor from "./pages/broll/BrollAvatarEditor";
import ActorsPage from "./pages/ActorsPage";
import ContentLibraryPage from "./pages/ContentLibrary";
import AnalyticsPage from "./pages/Analytics";
import AuditLogPage from "./pages/AuditLog";
import WebhooksPage from "./pages/Webhooks";
import NotificationsPage from "./pages/Notifications";
import SchedulesPage from "./pages/Schedules";
import { OperatorChatPopup } from "./components/OperatorChatPopup";
import { OperatorStudioProvider } from "./hooks/OperatorStudioContext";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { CommandPalette } from "./components/CommandPalette";
import { QueueDrawer } from "./components/QueueDrawer";
import { OnboardingModal } from "./components/OnboardingModal";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ToastViewport } from "./components/ui";
import { useAnalytics } from "./hooks/useAnalytics";
import { AuthContext, useAuthProvider } from "./hooks/useAuth";
import { ActiveBuildBanner } from "./components/ActiveBuildBanner";
import { PlatformStatusBanner } from "./components/PlatformStatusBanner";
import { GenerationCompleteNotifier } from "./components/GenerationCompleteNotifier";
import { ClientProvider } from "./hooks/useClientContext";
import { WhiteLabelProvider } from "./hooks/useWhiteLabel";

function AnalyticsTracker() {
  useAnalytics();
  return null;
}

function AppShell() {
  return (
    <ErrorBoundary>
      <div className="flex h-screen overflow-hidden bg-[#fafaf9]">
        <Sidebar />
        <div className="flex-1 flex flex-col overflow-hidden">
          <TopBar />
          <PlatformStatusBanner />
          <ActiveBuildBanner />
          <GenerationCompleteNotifier />
          <Routes>
            <Route path="/compose" element={<Navigate to="/pipeline" replace />} />
            <Route path="/workflow-canvas" element={<Navigate to="/pipeline" replace />} />
            <Route path="/workflow-builder" element={<Navigate to="/pipeline" replace />} />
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
                <ActorsPage />
              </main>
            } />
            <Route path="/characters" element={<Navigate to="/avatars?tab=cast" replace />} />
            <Route path="/bulk-avatars" element={<Navigate to="/avatars?tab=bulk" replace />} />
            <Route path="/content-library" element={
              <main className="flex-1 overflow-hidden">
                <ContentLibraryPage />
              </main>
            } />
            <Route path="/broll/studio/:formatId/:avatarId" element={
              <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
                <BrollStudioEditor />
              </main>
            } />
            <Route path="/broll/avatar/:avatarId" element={
              <main className="flex-1 overflow-hidden">
                <BrollAvatarEditor />
              </main>
            } />
            <Route path="*" element={
              <main className="flex-1 overflow-y-auto pb-20">
                <Routes>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/generate" element={<Generate />} />
                  <Route path="/drama" element={<AIDrama />} />
                  <Route path="/ai-drama" element={<Navigate to="/drama" replace />} />
                  <Route path="/episodes" element={<Episodes />} />
                  <Route path="/episodes/:id" element={<EpisodeDetail />} />
                  <Route path="/library" element={<LibraryPage />} />
                  <Route path="/sequences" element={<SequencesPage />} />
                  <Route path="/angles" element={<AnglesPage />} />
                  <Route path="/captions" element={<CaptionStylesPage />} />
                  <Route path="/clients" element={<ClientsPage />} />
                  <Route path="/brands" element={<Navigate to="/clients" replace />} />
                  <Route path="/hooks" element={<HookGeneratorPage />} />
                  <Route path="/ad-creatives" element={<AdCreativesPage />} />
                  <Route path="/performance" element={<PerformancePage />} />
                  <Route path="/winning-ads" element={<WinningAdsPage />} />
                  <Route path="/url-to-ad" element={<UrlToAdPage />} />
                  <Route path="/clone-reel" element={<CloneReelPage />} />
                  <Route path="/slideshow" element={<SlideshowPage />} />
                  <Route path="/editor" element={<VideoEditorPage />} />
                  <Route path="/broll" element={<BrollDashboard />} />
                  <Route path="/broll/studio/:formatId" element={<BrollStudio />} />
                  <Route path="/broll/phone-composite" element={<Navigate to="/broll/studio/phone_composite" replace />} />
                  <Route path="/broll/screen-record" element={<Navigate to="/broll/studio/screen_record" replace />} />
                  <Route path="/broll/text-overlay" element={<Navigate to="/broll/studio/text_overlay" replace />} />
                  <Route path="/broll/shorts-studio" element={<Navigate to="/broll/studio/shorts_studio" replace />} />
                  <Route path="/broll/talking-head" element={<Navigate to="/broll/studio/talking_head_cutaway" replace />} />
                  <Route path="/export" element={<ExportPage />} />
                  <Route path="/team" element={<TeamApprovalsPage />} />
                  <Route path="/publish-queue" element={<PublishQueuePage />} />
                  <Route path="/product-interactions" element={<ProductInteractionsPage />} />
                  <Route path="/competitor-ads" element={<CompetitorAdsPage />} />
                  <Route path="/content-scraper" element={<ContentScraperPage />} />
                  <Route path="/content-analyst" element={<ContentAnalystPage />} />
                  <Route path="/white-label" element={<WhiteLabelPage />} />
                  <Route path="/dubbing" element={<DubbingPage />} />
                  <Route path="/analytics" element={<AnalyticsPage />} />
                  <Route path="/series" element={<Navigate to="/episodes" replace />} />
                  <Route path="/workflows" element={<Workflows />} />
                  <Route path="/workflows/:id" element={<Workflows />} />
                  <Route path="/operator" element={<Navigate to="/studio" replace />} />
                  <Route path="/brand" element={<BrandKitPage />} />
                  <Route path="/prompts" element={<PromptsKB />} />
                  <Route path="/audit-log" element={<AuditLogPage />} />
                  <Route path="/webhooks" element={<WebhooksPage />} />
                  <Route path="/notifications" element={<NotificationsPage />} />
                  <Route path="/schedules" element={<SchedulesPage />} />
                  
                  <Route path="/settings" element={<SettingsPage />} />
                  
                  <Route path="*" element={<Dashboard />} />
                </Routes>
              </main>
            } />
          </Routes>
        </div>
        <AnalyticsTracker />
        <CommandPalette />
        <QueueDrawer />
        <OnboardingModal />
        <OperatorChatPopup />
        <ToastViewport />
      </div>
    </ErrorBoundary>
  );
}

export default function App() {
  const authValue = useAuthProvider();
  return (
    <AuthContext.Provider value={authValue}>
      <WhiteLabelProvider>
        <ClientProvider>
          <OperatorStudioProvider>
            <AppShell />
          </OperatorStudioProvider>
        </ClientProvider>
      </WhiteLabelProvider>
    </AuthContext.Provider>
  );
}
