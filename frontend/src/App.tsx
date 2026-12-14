import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminPage } from "./pages/AdminPage";
import { BoothPage } from "./pages/BoothPage";
import { SharePage } from "./pages/SharePage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/booth" element={<BoothPage />} />
        <Route path="/share" element={<SharePage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="*" element={<Navigate to="/booth" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
