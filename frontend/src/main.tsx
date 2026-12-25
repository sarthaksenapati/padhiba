import { createRoot } from "react-dom/client";
import "@fontsource-variable/anek-latin";
import "@fontsource-variable/anek-odia";
import "@fontsource-variable/anek-devanagari";
import "@fontsource-variable/anek-bangla";
import "@fontsource-variable/anek-gujarati";
import "@fontsource-variable/anek-gurmukhi";
import "@fontsource-variable/anek-tamil";
import "@fontsource-variable/anek-telugu";
import "@fontsource-variable/anek-kannada";
import "@fontsource-variable/anek-malayalam";
import "./style.css";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(<App />);
