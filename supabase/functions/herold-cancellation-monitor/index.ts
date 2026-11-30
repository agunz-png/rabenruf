import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";
import { createRemoteJWKSet, jwtVerify } from "npm:jose@5";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const jwks = createRemoteJWKSet(new URL("https://token.actions.githubusercontent.com/.well-known/jwks"));

function reply(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status, headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (req.method !== "POST") return reply({ error: "Methode nicht erlaubt." }, 405);
  try {
    const token = req.headers.get("Authorization")?.replace(/^Bearer\s+/i, "");
    if (!token) return reply({ error: "GitHub-Actions-Nachweis fehlt." }, 401);
    const { payload } = await jwtVerify(token, jwks, {
      issuer: "https://token.actions.githubusercontent.com",
      audience: "rabenruf-cancellation-monitor",
    });
    if (payload.repository !== "agunz-png/rabenruf" ||
        payload.ref !== "refs/heads/main" ||
        payload.workflow_ref !== "agunz-png/rabenruf/.github/workflows/herold.yml@refs/heads/main") {
      return reply({ error: "Dieser Herold-Lauf ist nicht zugelassen." }, 403);
    }

    const url = Deno.env.get("SUPABASE_URL");
    const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
    if (!url || !serviceKey) return reply({ error: "Serverkonfiguration fehlt." }, 500);
    const admin = createClient(url, serviceKey, { auth: { persistSession: false, autoRefreshToken: false } });
    let body: { detections?: unknown };
    try { body = await req.json(); } catch { return reply({ error: "Ungültige Anfrage." }, 400); }
    if (!Array.isArray(body.detections) || body.detections.length > 100) {
      return reply({ error: "Ungültige Absage-Meldungen." }, 422);
    }

    let created = 0, skipped = 0;
    for (const raw of body.detections) {
      if (!raw || typeof raw !== "object") { skipped++; continue; }
      const item = raw as Record<string, unknown>;
      const eventId = String(item.event_id || "");
      const sourceUrl = String(item.source_url || "");
      const evidence = String(item.evidence || "").trim().slice(0, 700);
      if (!/^[A-Za-z0-9_-]{1,120}$/.test(eventId) || !evidence) { skipped++; continue; }
      let parsedUrl: URL;
      try { parsedUrl = new URL(sourceUrl); } catch { skipped++; continue; }
      if (parsedUrl.protocol !== "https:" && parsedUrl.protocol !== "http:") { skipped++; continue; }

      const { data: decision, error: decisionError } = await admin.from("herold_decisions")
        .select("event_id,status,event").eq("event_id", eventId).maybeSingle();
      if (decisionError) throw decisionError;
      if (!decision || decision.status !== "approved" || !decision.event ||
          decision.event.status === "cancelled") { skipped++; continue; }

      const { data: prior, error: priorError } = await admin.from("herold_update_requests")
        .select("id,status,proposed_event").eq("event_id", eventId)
        .order("created_at", { ascending: false }).limit(20);
      if (priorError) throw priorError;
      if ((prior || []).some((row: any) =>
        row.status === "pending" ||
        (row.proposed_event?.status === "cancelled" && row.status === "rejected")
      )) { skipped++; continue; }

      const oldEvent = decision.event as Record<string, unknown>;
      const proposed = {
        ...oldEvent,
        status: "cancelled",
        cancellation_evidence: evidence,
        cancellation_source: parsedUrl.toString(),
        cancellation_detected_at: new Date().toISOString(),
      };
      const { error: insertError } = await admin.from("herold_update_requests").insert({
        event_id: eventId, old_event: oldEvent, proposed_event: proposed, status: "pending",
      });
      if (insertError) {
        if (insertError.code === "23505") { skipped++; continue; }
        throw insertError;
      }
      created++;
    }
    return reply({ ok: true, created, skipped });
  } catch (error) {
    console.error("Absageprüfung fehlgeschlagen:", error);
    return reply({ error: error instanceof Error ? error.message : "Interner Fehler." }, 500);
  }
});
