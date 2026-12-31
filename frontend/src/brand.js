// The brand and the look, in one place. Screens take colours and sizes from here, never their own.
import logoOnDark from "./assets/kesar-valley-logo.svg";
import logoOnLight from "./assets/logo-color.svg";

export const BRAND = {
  name: "Customer Register",             // shown in the menu, on the login page and the browser tab; empty shows the solution's name
  logoOnDark,   // on the dark menu and the login page
  logoOnLight,
  primary: "#b45309",   // the main colour, as # and six digits
  glow: "#fbbf24",      // the second light on the login page: a lighter shade of the main colour
  page: "#f4f6fa",      // behind the white panels
  pageWidth: 1680,      // screens start beside the menu and use the width up to here, so lines stay readable
  line: "#e6eaf0",      // thin lines and panel edges
  attention: "#f97316", // the outline of a figure that needs a look
  soft: "#64748b",      // quiet text
  rail: "#0f172a",
  railHover: "#1e293b",
  railText: "#94a3b8",
  series: ["#257de0", "#f47230", "#00b894"],  // chart lines, in this fixed order; safe for colour-blind readers
  shadow: "0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 16px rgba(15, 23, 42, 0.04)",
};

// A colour thinned to a share of itself (0 to 1): for a glow or a soft background.
export const thin = (colour, share) => `rgba(${[1, 3, 5].map((at) => parseInt(colour.slice(at, at + 2), 16)).join(", ")}, ${share})`;

// Handed to antd once, in main.jsx. Every standard part follows it.
export const THEME = {
  token: { colorPrimary: BRAND.primary, colorLink: BRAND.primary, borderRadius: 6, borderRadiusLG: 12,
           fontFamily: "Roboto, sans-serif", fontSize: 14, controlHeight: 36, colorBgLayout: BRAND.page,
           colorText: "#0f172a", colorTextSecondary: BRAND.soft, colorBorderSecondary: BRAND.line },
  components: {
    Table: { headerBg: "#f8fafc", headerColor: BRAND.soft, headerSplitColor: "transparent", rowHoverBg: "#f8fafc", cellPaddingBlock: 12 },
    Button: { fontWeight: 500, primaryShadow: "none", defaultShadow: "none" },
    Card: { headerFontSize: 15 },
    Form: { labelColor: "#334155", itemMarginBottom: 20 },
  },
};
