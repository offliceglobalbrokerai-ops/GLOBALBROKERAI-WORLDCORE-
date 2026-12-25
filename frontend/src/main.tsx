import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import MobileNavigation from "./MobileNavigation";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);

const mobileNavigationRoot = document.getElementById("mobile-navigation-root");
if (mobileNavigationRoot) {
  ReactDOM.createRoot(mobileNavigationRoot).render(
    <React.StrictMode>
      <MobileNavigation />
    </React.StrictMode>
  );
}
