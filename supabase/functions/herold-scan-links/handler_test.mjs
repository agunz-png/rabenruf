import { test } from "node:test";
import assert from "node:assert/strict";
import { generateKeyPair, SignJWT } from "npm:jose@6.2.3";
import { makeHandler } from "./handler.ts";
const {publicKey, privateKey} = await generateKeyPair("RS256");
const wrongKey = (await generateKeyPair("RS256")).privateKey;
const issuer = "https://token.actions.githubusercontent.com";
const audience = "https://xsrcdvtavnftwkndcfsr.supabase.co/functions/v1/herold-scan-links";
const workflow = "agunz-png/rabenruf/.github/workflows/herold.yml@refs/heads/main";
const claims = {
  repository_id:"1358811508",repository_owner_id:"325505415",repository:"agunz-png/rabenruf",
  ref:"refs/heads/main",workflow_ref:workflow,job_workflow_ref:workflow,
  runner_environment:"github-hosted",event_name:"push",
};
const ids=["eu-source-02261a0c31428b1f","eu-source-2006269c4b8e75a1"];
const sign = (overrides={}, config={}) => new SignJWT({...claims,...overrides})
  .setProtectedHeader({alg:"RS256"}).setIssuedAt()
  .setNotBefore("0s").setExpirationTime(config.exp ?? "5m")
  .setIssuer(config.iss ?? issuer).setAudience(config.aud ?? audience)
  .sign(config.key ?? privateKey);
const env = (name) => ({SUPABASE_URL:"https://db.example",SUPABASE_SERVICE_ROLE_KEY:"test-only"})[name];
const request = (token, method="GET") => new Request(audience+"?select=*", {method,headers:token ? {Authorization:"Bearer "+token} : {}});
let reads=0;
const mockDb = (url, opts) => {
  reads++;
  assert.equal(String(url.origin), "https://db.example");
  assert.equal(url.pathname, "/rest/v1/herold_duplicate_links");
  assert.equal(url.searchParams.get("select"), "candidate_id");
  assert.equal(opts.headers.apikey,"test-only");
  return Response.json(url.searchParams.has("candidate_id") ? [] : ids.map(candidate_id=>({candidate_id,extra:"not returned"})));
};
const handler=makeHandler(async()=>publicKey,env,mockDb);
test("reads only linked IDs for authorized main workflow, all allowed events",async()=>{
  for(const event_name of ["push","schedule","workflow_dispatch"]){
    const response=await handler(request(await sign({event_name})));
    assert.equal(response.status,200);
    assert.equal(response.headers.get("cache-control"),"no-store");
    assert.deepEqual(await response.json(),{candidate_ids:ids});
  }
  assert.equal(reads,6);
});
test("wrong repo, owner, workflow, runner, ref, trigger or HTTP method never reads database",async()=>{
  const before=reads;
  for(const overrides of [{repository_id:"0"},{repository_owner_id:"0"},{workflow_ref:"other"},{job_workflow_ref:"other"},{ref:"refs/heads/dev"},{runner_environment:"self-hosted"},{event_name:"pull_request_target"}]){
    assert.equal((await handler(request(await sign(overrides)))).status,403);
  }
  assert.equal((await handler(request(await sign(),"POST"))).status,405);
  assert.equal(reads,before);
});
test("no token, bad signature, audience, issuer and expiration never read database",async()=>{
  const before=reads;
  for(const config of [{key:wrongKey},{aud:"wrong"},{iss:"wrong"},{exp:"-30s"}]){
    assert.equal((await handler(request(await sign({},config)))).status,401);
  }
  assert.equal((await handler(request())).status,401);
  assert.equal(reads,before);
});
test("database failure does not return empty successful list",async()=>{
  const broken=makeHandler(async()=>publicKey,env,()=>new Response("db error",{status:500}));
  assert.equal((await broken(request(await sign()))).status,503);
});
