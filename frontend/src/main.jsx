import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import "./index.css";
import Layout from "./components/Layout.jsx";
import HomePage from "./pages/HomePage.jsx";
import DistrictPage from "./pages/DistrictPage.jsx";
import AccuracyPage from "./pages/AccuracyPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import AboutPage from "./pages/AboutPage.jsx";

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <HomePage /> },
      { path: "/district/:name", element: <DistrictPage /> },
      { path: "/accuracy", element: <AccuracyPage /> },
      { path: "/dashboard", element: <DashboardPage /> },
      { path: "/about", element: <AboutPage /> },
    ],
  },
]);

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
