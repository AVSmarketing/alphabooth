import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminPage } from "./pages/AdminPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { BoothPage } from "./pages/BoothPage";
import { LauncherPage } from "./pages/LauncherPage";
import { SetupWizardPage } from "./pages/SetupWizardPage";
import { SharePage } from "./pages/SharePage";
import { SlideshowPage } from "./pages/SlideshowPage";
import { TemplateEditorPage } from "./pages/TemplateEditorPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/launcher" element={<LauncherPage />} />
        <Route path="/setup" element={<SetupWizardPage />} />
        <Route path="/setup/:eventId" element={<SetupWizardPage />} />
        <Route path="/booth" element={<BoothPage />} />
        <Route path="/share" element={<SharePage />} />
        <Route path="/slideshow" element={<SlideshowPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/editor" element={<TemplateEditorPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="*" element={<Navigate to="/launcher" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
