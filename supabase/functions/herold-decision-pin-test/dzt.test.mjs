import {test} from "node:test";
import assert from "node:assert/strict";
import {dztSourceMetadata,dztAttributedInfo} from "../_shared/rabenruf-dzt.ts";
const row={source_provider:"Open Data Germany",source_license:"https://creativecommons.org/licenses/by-sa/4.0/",source:"https://example.org/event/1",source_creator:"Tourismus",source_updated_at:"2026-12-01"};
test("DZT source metadata survives description edits and source credit stays within limit",()=>{
 const m=dztSourceMetadata(row);assert.equal(m.source_creator,"Tourismus");
 const info=dztAttributedInfo("x".repeat(2000),m);assert.ok(info.length<=2000);assert.ok(info.endsWith(m.source_attribution));
 assert.equal(dztAttributedInfo(info,m),info);
});
test("DZT needs explicit approved licence; other providers unchanged",()=>{
 assert.throws(()=>dztSourceMetadata({...row,source_license:"https://creativecommons.org/publicdomain/mark/1.0/"}));
 assert.throws(()=>dztSourceMetadata({...row,source:""}));
 assert.equal(dztSourceMetadata({source_provider:"Mirimor"}),null);
 assert.equal(dztAttributedInfo("existing",null),"existing");
});
