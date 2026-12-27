import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter } from "react-router-dom";
import { App } from "./App";
import { WebBoot } from "./web/boot";
import { WEB } from "./web/mode";
import "./index.css";

const root = createRoot(document.getElementById("root")!);
if (WEB) {
  // The web app is a static site: hash routes work on any host, deep links included.
  root.render(
    <WebBoot>
      <StrictMode>
        <HashRouter>
          <App />
        </HashRouter>
      </StrictMode>
    </WebBoot>,
  );
} else {
  root.render(
    <StrictMode>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </StrictMode>,
  );
}
