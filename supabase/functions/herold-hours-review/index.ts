import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";
const origins=new Set(["https://rabenruf-test.vercel.app","https://rabenruf.ch","https://www.rabenruf.ch","https://agunz-png.github.io"]);
const headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization, apikey, content-type, x-client-info","Access-Control-Allow-Methods":"POST, OPTIONS"};
const reply=(obj:unknown,status=200)=>new Response(JSON.stringify(obj),{status,headers:{...headers,"Content-Type":"application/json"}});
function normalizeDailyRange(open: string, close: string, nextDay: boolean) {
  const valid = (t: string) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t);
  if (!valid(open) || !(valid(close) || close === "24:00") || open === close) return null;
  if (close === "00:00") close = "24:00";
  const overnight = close < open;
  if (overnight && !nextDay) return null;
  if (!overnight && nextDay) return null;
  return { open, close, ...(overnight ? { closeNextDay: true } : {}) };
}

Deno.serve(async req=>{
 if(req.method==="OPTIONS")return new Response("ok",{headers});
 if(req.method!=="POST")return reply({error:"Methode nicht erlaubt"},405);
 if(!origins.has(req.headers.get("Origin")||""))return reply({error:"Herkunft nicht erlaubt"},403);
 const url=Deno.env.get("SUPABASE_URL"),anon=Deno.env.get("SUPABASE_ANON_KEY"),service=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
 const token=(req.headers.get("Authorization")||"").replace(/^Bearer\s+/i,"");
 if(!url||!anon||!service||!token)return reply({error:"Anmeldung fehlt"},401);
 const auth=createClient(url,anon,{auth:{persistSession:false}});
 const {data:{user},error}=await auth.auth.getUser(token);
 if(error||!user||user.email?.toLowerCase()!=="agunz@bluewin.ch"||!user.email_confirmed_at)return reply({error:"Keine Admin-Berechtigung"},403);
 try{
  const payload=await req.json();
  const db=createClient(url,service,{auth:{persistSession:false}});
  if(payload.action==="list"){
   const {data,error:readError}=await db.from("herold_hours_review_decisions").select("proposal_key,status");
   if(readError)throw readError;
   return reply({ok:true,decisions:data||[]});
  }
  if(payload.action==="reject"){
   const key=String(payload.proposal_key||"");
   if(!/^[A-Za-z0-9_|-]{8,180}$/.test(key))
    return reply({error:"Ungültiger Vorschlag"},422);
   const {error:writeError}=await db.from("herold_hours_review_decisions").upsert({proposal_key:key,status:"rejected",updated_at:new Date().toISOString()},{onConflict:"proposal_key"});
   if(writeError)throw writeError;
   return reply({ok:true});
  }
  const id=String(payload.event_id||"");
  if(!/^[A-Za-z0-9_-]{1,120}$/.test(id))return reply({error:"Ungültige ID"},422);
  const {data:row,error:readError}=await db.from("herold_decisions").select("event,status").eq("event_id",id).single();
  if(readError||row?.status!=="approved"||!row.event)return reply({error:"Bestätigter Eintrag nicht gefunden"},404);
  const event=row.event;
  const days=payload.dailyHours;
  if(!Array.isArray(days)||days.length<1||days.length>8)return reply({error:"Ungültige Tagesliste"},422);
  const seen=new Set<string>();
  const replacement=new Map<string, any>();
  const valid=days.every((d:any)=>{
   const date=String(d?.date||""),open=String(d?.open||""),close=String(d?.close||"");
   const range=normalizeDailyRange(open,close,d?.closeNextDay===true);
   if(!/^20\d{2}-\d{2}-\d{2}$/.test(date)||!range||date<String(event.start)||date>String(event.end||event.start)||seen.has(date))return false;
   seen.add(date);replacement.set(date,{date,...range});return true;
  });
  if(!valid)return reply({error:"Tageszeiten passen nicht zum Termin"},422);
  // Apply only the reviewed dates. Previously confirmed days stay intact.
  const saved=new Map<string,any>();
  for(const d of Array.isArray(event.dailyHours)?event.dailyHours:[]){
   if(d&&typeof d.date==="string"&&d.date>=String(event.start)&&d.date<=String(event.end||event.start))saved.set(d.date,d);
  }
  for(const [date,day] of replacement)saved.set(date,day);
  if(saved.size>8)return reply({error:"Zu viele Tageszeiten"},422);
  const updated={...event,dailyHours:[...saved.values()].sort((a,b)=>a.date.localeCompare(b.date))};
  const {error:writeError}=await db.from("herold_decisions").update({event:updated,updated_at:new Date().toISOString()}).eq("event_id",id).eq("status","approved");
  if(writeError)throw writeError;
  const proposalKey=String(payload.proposal_key||"");
  if(proposalKey && /^[A-Za-z0-9_|-]{8,180}$/.test(proposalKey)){
   const {error:decisionError}=await db.from("herold_hours_review_decisions")
    .upsert({proposal_key:proposalKey,status:"approved",updated_at:new Date().toISOString()},{onConflict:"proposal_key"});
   if(decisionError)throw decisionError;
  }
  return reply({ok:true});
 }catch(error){return reply({error:error instanceof Error?error.message:"Fehler"},500);}
});