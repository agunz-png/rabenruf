import { createRemoteJWKSet, jwtVerify } from "npm:jose@6.2.3";

const issuer = "https://token.actions.githubusercontent.com";
const audience = "https://xsrcdvtavnftwkndcfsr.supabase.co/functions/v1/herold-scan-links";
const workflow = "agunz-png/rabenruf/.github/workflows/herold.yml@refs/heads/main";
const githubKeys = createRemoteJWKSet(new URL(`${issuer}/.well-known/jwks`));
const allowedEvents = new Set(["push", "schedule", "workflow_dispatch"]);
const validId = /^[A-Za-z0-9_-]{1,120}$/;

const json = (body: unknown, status = 200) => Response.json(body, {
  status,
  headers: { "Cache-Control": "no-store" },
});

export function makeHandler(
  keys = githubKeys,
  env = (name: string) => Deno.env.get(name),
  fetchDb = fetch,
) {
  return async (req: Request): Promise<Response> => {
    if (req.method !== "GET") return json({ error: "METHOD_NOT_ALLOWED" }, 405);
    const authorization = req.headers.get("Authorization") ?? "";
    if (authorization.length > 16000 || !authorization.startsWith("Bearer ")) {
      return json({ error: "UNAUTHORIZED" }, 401);
    }
    try {
      const { payload } = await jwtVerify(authorization.slice(7), keys, {
        issuer, audience, algorithms: ["RS256"],
        requiredClaims: ["exp", "iat", "nbf"],
        maxTokenAge: "10 min",
        clockTolerance: 5,
      });
      if (payload.repository_id !== "1358811508" ||
          payload.repository_owner_id !== "325505415" ||
          payload.repository !== "agunz-png/rabenruf" ||
          payload.ref !== "refs/heads/main" ||
          payload.workflow_ref !== workflow ||
          (payload.job_workflow_ref !== undefined && payload.job_workflow_ref !== workflow) ||
          payload.runner_environment !== "github-hosted" ||
          typeof payload.event_name !== "string" || !allowedEvents.has(payload.event_name)) {
        return json({ error: "FORBIDDEN" }, 403);
      }
    } catch {
      return json({ error: "UNAUTHORIZED" }, 401);
    }

    // Keep the privileged database credential inside Supabase. Only IDs from
    // this table can be returned, and callers cannot supply query parameters.
    try {
      const supabaseUrl = env("SUPABASE_URL");
      const serviceKey = env("SUPABASE_SERVICE_ROLE_KEY");
      if (!supabaseUrl || !serviceKey) throw new Error("Database unavailable");
      const endpoint = new URL("/rest/v1/herold_duplicate_links", supabaseUrl);
      endpoint.search = new URLSearchParams({ select: "candidate_id", order: "candidate_id.asc", limit: "500" }).toString();
      const ids: string[] = [];
      const seen = new Set<string>();
      while (true) {
        const response = await fetchDb(endpoint, {
          redirect: "error",
          signal: AbortSignal.timeout(10000),
          headers: { apikey: serviceKey, Authorization: `Bearer ${serviceKey}`, Accept: "application/json" },
        });
        if (!response.ok) throw new Error("Link read failed");
        const rows = await response.json();
        if (!Array.isArray(rows) || rows.length > 500) throw new Error("Invalid link page");
        if (rows.length === 0) break;
        for (const row of rows) {
          const id = row?.candidate_id;
          if (typeof id !== "string" || !validId.test(id) || seen.has(id)) throw new Error("Invalid link ID");
          ids.push(id);
          seen.add(id);
        }
        endpoint.searchParams.set("candidate_id", `gt.${ids.at(-1)}`);
      }
      return json({ candidate_ids: ids });
    } catch {
      return json({ error: "LINK_READ_FAILED" }, 503);
    }
  };
}

