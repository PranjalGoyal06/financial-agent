import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";

import { AppLayout } from "./components/AppLayout";
import { PageLoader } from "./components/PageLoader";

const HomePage = lazy(() => import("./features/home/HomePage"));
const PortfolioPage = lazy(() => import("./features/portfolio/PortfolioPage"));
const ChatLayout = lazy(() => import("./features/chat/ChatLayout"));
const ChatHome = lazy(() => import("./features/chat/ChatHome"));
const ChatPage = lazy(() => import("./features/chat/ChatPage"));
const ResearchPage = lazy(() => import("./features/research/ResearchPage"));
const LibraryPage = lazy(() => import("./features/library/LibraryPage"));
const SettingsPage = lazy(() => import("./features/settings/SettingsPage"));

const page = (node: ReactNode) => <Suspense fallback={<PageLoader />}>{node}</Suspense>;

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/home" replace /> },
      { path: "home", element: page(<HomePage />) },
      { path: "portfolio", element: page(<PortfolioPage />) },
      {
        path: "chat",
        element: page(<ChatLayout />),
        children: [
          { index: true, element: page(<ChatHome />) },
          { path: ":sessionId", element: page(<ChatPage />) },
        ],
      },
      { path: "research/:runId?", element: page(<ResearchPage />) },
      { path: "library", element: page(<LibraryPage />) },
      { path: "settings", element: page(<SettingsPage />) },
      { path: "*", element: <Navigate to="/home" replace /> },
    ],
  },
]);
