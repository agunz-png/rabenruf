// This function uses a GitHub Actions OIDC token, not a Supabase user JWT.
// Deploy only this function with --no-verify-jwt; makeHandler verifies every request.
import { makeHandler } from "./handler.ts";

Deno.serve(makeHandler());
