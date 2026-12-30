type Data = Record<string, unknown>;
const provider = "Open Data Germany";
const licenses = new Set([
  "https://creativecommons.org/licenses/by/4.0/",
  "https://creativecommons.org/licenses/by-sa/4.0/",
  "https://creativecommons.org/publicdomain/zero/1.0/",
]);
const text = (value:unknown, max:number) => String(value??"").trim().slice(0,max);

// Approval takes metadata from the stored Herold source, not client overrides.
export function dztSourceMetadata(fund:Data) {
  if(fund.source_provider!==provider) return null;
  const license=text(fund.source_license,200);
  const source=text(fund.source,500);
  if(!licenses.has(license)||!/^https?:\/\/[^\s]+$/i.test(source))
    throw new Error("Open Data Germany: Lizenz oder Originalquelle fehlt.");
  const creator=text(fund.source_creator,180);
  const updated=text(fund.source_updated_at,30);
  const attribution="Datenquelle: Open Data Germany; Datenanbieter: "+(creator||"nicht angegeben")+
    "; Lizenz: "+license+"; Originaldatensatz: "+source+(updated?"; Datenstand: "+updated:"");
  return {source_provider:provider,source_license:license,source_creator:creator,
    source_updated_at:updated,source_attribution:attribution};
}
export function dztAttributedInfo(info:string, metadata:ReturnType<typeof dztSourceMetadata>){
  if(!metadata) return info;
  const attribution=metadata.source_attribution;
  // Always keep credit within the field cap, even after editing the description.
  if(info.includes(attribution)) return info;
  return (info.slice(0,Math.max(0,2000-attribution.length-2)).trim()+"\n\n"+attribution).trim();
}
