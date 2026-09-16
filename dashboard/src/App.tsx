import { Route, Routes } from "react-router-dom";
import { DatasetGate } from "./components/DatasetGate";
import { Shell } from "./components/layout/Shell";
import { Analytics } from "./pages/Analytics";
import { Dashboard } from "./pages/Dashboard";
import { Evidence } from "./pages/Evidence";
import { Geography } from "./pages/Geography";
import { LiveStream } from "./pages/LiveStream";

export default function App() {
  return (
    <Shell>
      <DatasetGate>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/live" element={<LiveStream />} />
          <Route path="/evidence" element={<Evidence />} />
          <Route path="/geography" element={<Geography />} />
          <Route path="/analytics" element={<Analytics />} />
        </Routes>
      </DatasetGate>
    </Shell>
  );
}
