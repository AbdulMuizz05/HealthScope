import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import Medicines from "./pages/Medicines";
import MedicineDetail from "./pages/MedicineDetail";
import Companies from "./pages/Companies";
import CompanyDetail from "./pages/CompanyDetail";
import LabPrices from "./pages/LabPrices";
import Facilities from "./pages/Facilities";
import Services from "./pages/Services";
import PriceChanges from "./pages/PriceChanges";
import DataQuality from "./pages/DataQuality";
import CrudLab from "./pages/CrudLab";
import ExtendedDirectory from "./pages/ExtendedDirectory";
import ProjectTools from "./pages/ProjectTools";

const links = [
  ["/medicines", "Medicines"],
  ["/companies", "Companies"],
  ["/labs", "Lab Prices"],
  ["/facilities", "Facilities"],
  ["/services", "Services"],
  ["/directory", "Centres & Packages"],
  ["/price-changes", "Price Changes"],
  ["/data-quality", "Data & Sources"],
  ["/crud-lab", "CRUD Lab"],
  ["/project-tools", "Project Tools"],
];

function useTheme() {
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem("hs_theme") || "dark"; } catch { return "dark"; }
  });
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("hs_theme", theme); } catch { /* ignore */ }
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "dark" ? "light" : "dark"))];
}

export default function App() {
  const [theme, toggle] = useTheme();
  return (
    <>
      <nav className="nav">
        <Link to="/" className="logo">
          <span className="logo-mark">⚕</span>HealthScope
        </Link>
        <span className="logo-tag">Student project · not a government website</span>
        <span className="nav-spacer" />
        {links.map(([to, label]) => (
          <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "active" : "")}>
            {label}
          </NavLink>
        ))}
        <button className="theme-btn" onClick={toggle} aria-label="Switch light/dark theme" title="Switch light/dark theme">
          {theme === "dark" ? "☀" : "☾"}
        </button>
      </nav>
      <main className="wrap">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/medicines" element={<Medicines />} />
          <Route path="/medicines/:reg" element={<MedicineDetail />} />
          <Route path="/companies" element={<Companies />} />
          <Route path="/companies/:id" element={<CompanyDetail />} />
          <Route path="/labs" element={<LabPrices />} />
          <Route path="/facilities" element={<Facilities />} />
          <Route path="/services" element={<Services />} />
          <Route path="/price-changes" element={<PriceChanges />} />
          <Route path="/data-quality" element={<DataQuality />} />
          <Route path="/crud-lab" element={<CrudLab />} />
          <Route path="/directory" element={<ExtendedDirectory />} />
          <Route path="/directory/:kind" element={<ExtendedDirectory />} />
          <Route path="/project-tools" element={<ProjectTools />} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Routes>
      </main>
      <footer>HealthScope · Advanced Databases project · Prices from DRAP-published data · Map © OpenStreetMap contributors · Demo records are labelled.</footer>
    </>
  );
}
