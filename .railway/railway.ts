import { defineRailway, project, service } from "railway/iac";

// Last resort for a per-service CaC repo. Prefer one .railway file for the
// project and drop this if you later combine services into that file.
export const partial = "chakravyuh-backend";

export default defineRailway(() => {
  const chakravyuh_backend = service("chakravyuh-backend", {
    start: "uvicorn app:app --app-dir mock_api --host 0.0.0.0 --port $PORT",
    // builder from CaC: "RAILPACK"
  });
  return project("chakravyuh-backend", {
    resources: [chakravyuh_backend],
  });
});
