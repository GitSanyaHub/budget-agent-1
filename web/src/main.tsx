import { AnimatePresence, motion } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "sonner";
import { CommandPalette } from "./components/CommandPalette";
import { MobileNav, Sidebar } from "./components/Shell";
import "./index.css";
import { StoreProvider, useStore } from "./lib/store";
import { Analytics } from "./pages/Analytics";
import { Chat } from "./pages/Chat";
import { Journal } from "./pages/Journal";
import { Limits } from "./pages/Limits";
import { Operations } from "./pages/Operations";
import { Overview } from "./pages/Overview";
import { Questions } from "./pages/Questions";
import { UploadPage } from "./pages/Upload";

const PAGES = {
  overview: Overview, upload: UploadPage, questions: Questions, operations: Operations,
  analytics: Analytics, limits: Limits, chat: Chat, journal: Journal,
};

function App() {
  const { page, dark } = useStore();
  const Page = PAGES[page];
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="min-w-0 flex-1 px-4 pb-28 pt-6 sm:px-8 lg:pb-10 lg:pt-8">
        <div className="mx-auto max-w-[1280px]">
          <AnimatePresence mode="wait">
            <motion.div key={page} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}>
              <Page />
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
      <MobileNav />
      <CommandPalette />
      <Toaster theme={dark ? "dark" : "light"} position="bottom-right" richColors closeButton
        toastOptions={{ style: { fontFamily: "Inter Variable", borderRadius: 14 } }} />
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StoreProvider>
      <App />
    </StoreProvider>
  </StrictMode>,
);
