/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module "@mui/icons-material/*" {
  import type { SvgIconComponent } from "@mui/material/SvgIcon";
  const icon: SvgIconComponent;
  export default icon;
}
