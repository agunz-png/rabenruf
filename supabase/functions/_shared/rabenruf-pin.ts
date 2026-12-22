type Data = Record<string, unknown>;
type Pin = { lat: number; lng: number };
export type PinResult = Pin & { pin_status: "verified" | "approximate"; pin_source: string } |
  { lat: null; lng: null; pin_status: "needs_review"; pin_source: "" };
const needsReview: PinResult = { lat:null, lng:null, pin_status:"needs_review", pin_source:"" };
const clean = (v:unknown) => typeof v==="string" ? v.trim().slice(0,240) : "";
const canon = (v:unknown) => clean(v).normalize("NFD").replace(/\p{M}/gu,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
const part = (v:unknown) => canon(v).split(" ").filter(w=>w&&!["le","la","les","de","du","des","d","l"].includes(w)).join(" ");
function normalizedLocation(x:Data,key:string){
  const value=canon(x[key]),city=canon(x.city),country=canon(x.country);
  if(key==="venue"&&value===city)return "";
  if(key==="address"&&[city,city+" "+country,country+" "+city].includes(value))return "";
  return value;
}
export const locationChanged = (a:Data,b:Data) => ["city","country","postcode","address","venue"].some(k=>normalizedLocation(a,k)!==normalizedLocation(b,k));
const countries:Record<string,string> = { frankreich:"fr",france:"fr",fr:"fr", deutschland:"de",de:"de", schweiz:"ch",ch:"ch", osterreich:"at",at:"at", italien:"it",it:"it", belgien:"be",be:"be", niederlande:"nl",nl:"nl", luxemburg:"lu",lu:"lu", spanien:"es",es:"es", portugal:"pt",pt:"pt", danemark:"dk",dk:"dk", schweden:"se",se:"se", norwegen:"no",no:"no", finnland:"fi",fi:"fi", polen:"pl",pl:"pl", tschechien:"cz",cz:"cz", ungarn:"hu",hu:"hu", "vereinigtes konigreich":"gb",gb:"gb", irland:"ie",ie:"ie" };
function finite(v:unknown) { return typeof v==="number" || (typeof v==="string" && v.trim()!== "") ? Number(v): NaN; }
export function readPin(value: Data):Pin|null {
  const lat=finite(value.lat),lng=finite(value.lng);
  return Number.isFinite(lat)&&Number.isFinite(lng)&&Math.abs(lat)<=90&&Math.abs(lng)<=180&&(lat!==0||lng!==0)?{lat,lng}:null;
}
const entries=(v:unknown)=>Array.isArray(v)?v:[v];
function nearby(a:Pin,b:Pin){
  const lat=(a.lat+b.lat)*Math.PI/360;
  return Math.hypot(a.lat-b.lat,(a.lng-b.lng)*Math.cos(lat))<=0.002;
}
const verified=(p:Pin,source:string):PinResult=>({...p,pin_status:"verified",pin_source:source});
const approximate=(p:Pin,source:string):PinResult=>({...p,pin_status:"approximate",pin_source:source});
function areaMatches(actual:unknown, expected:unknown) {
  return entries(actual).some(v=>canon(v)===canon(expected)||canon(v).startsWith(canon(expected)+" en "));
}
function lookupInput(event:Data) {
  const city=clean(event.city), country=clean(event.country), venue=clean(event.venue);
  const address=clean(event.address);
  const cc=countries[canon(country)]||"";
  const explicit=clean(event.postcode);
  // In the app the postcode often lives inside the address field, not in a separate field.
  const postalPatterns:Record<string,RegExp>={ fr:/\b\d{5}\b/, it:/\b\d{5}\b/,
    de:/\b\d{5}\b/, ch:/\b\d{4}\b/, at:/\b\d{4}\b/ };
  const pattern=postalPatterns[cc];
  const postcode=explicit || (pattern ? address.match(pattern)?.[0] || "" : "");
  const components=address.split(",").map(x=>x.trim()).filter(Boolean);
  const street=components.find(x=>canon(x)!==canon(city)&&!canon(x).startsWith(canon(city)+" ")&&canon(x)!==canon(country)&&canon(x)!==cc&&
      !(postcode&&canon(x).startsWith(canon(postcode)+" "))&&canon(x)!==canon(postcode))||"";
  const venueTerm=part(venue)===part(city)?"":venue;
  const term=street||venueTerm;
  return {city,country,venue:venueTerm,street,term,postcode,cc};
}
function exactLabel(actual:unknown, expected:string, city:string) {
  const wanted=part(expected), place=part(city);
  const names=[place,part(canon(city).split(" en ")[0])].filter(s=>s.length>=5);
  const variants=[wanted,...names.filter(s=>wanted.endsWith(" "+s)).map(s=>wanted.slice(0,-s.length-1))];
  return entries(actual).some(v=>variants.includes(part(v)));
}
export async function resolvePin(event:Data, options:{previous?:Data; source?:Data; key?:string; request?:typeof fetch}={}):Promise<PinResult> {
  let previousApproximation:PinResult|null=null;
  if(options.previous&&!locationChanged(options.previous,event)) {
    const p=readPin(options.previous);
    if(p&&options.previous.pin_status!=="needs_review"){
      if(options.previous.pin_status==="approximate"||options.previous.pin_status==="locality")
        previousApproximation=approximate(p,clean(options.previous.pin_source)||"preserved");
      else return verified(p,clean(options.previous.pin_source)||"preserved");
    }
  }
  const {city,venue,street,term,postcode,cc}=lookupInput(event);
  if(!city||!cc)return needsReview;
  const trusted=options.source;
  const inFrance=(p:Pin)=>p.lat>=41&&p.lat<=52&&p.lng>=-6&&p.lng<=10;
  // Retain supplied coordinates only when the supplied location is unchanged.
  // DATAtourisme's country alone is not proof of venue-level accuracy.
  let sourceFallback:PinResult|null=previousApproximation;
  if(trusted&&!locationChanged(trusted,event)){
    const pin=readPin(trusted);
    const provider=canon(trusted.source_provider);
    if(pin&&trusted.geo_verified===true)return verified(pin,"source");
    if(pin&&provider==="datatourisme"&&cc==="fr"&&inFrance(pin))sourceFallback=approximate(pin,"datatourisme");
  }
  if(!term||part(term).length<4||part(term)===part(city))return sourceFallback||needsReview;
  const request=options.request||fetch;
  const text=[term,postcode,city].filter(Boolean).join(" ");
  if(cc==="fr") {
    try {
      const q=new URLSearchParams({q:text,index:"address,poi",limit:"15"});
      const response=await request("https://data.geopf.fr/geocodage/search?"+q,{signal:AbortSignal.timeout(4500),redirect:"error"});
      if(response.ok){
        const json=await response.json();
        const found:Pin[]=[];
        for(const f of Array.isArray(json?.features)?json.features:[]){
          const p=f?.properties||{}, coords=f?.geometry?.coordinates;
          if(!Array.isArray(coords)||f?.geometry?.type!=="Point")continue;
          if(!(Number(p.score)>=0.6)||!(areaMatches(p.city,city)||areaMatches(p.oldcity,city)))continue;
          if(postcode&&!entries(p.postcode).some(v=>canon(v)===canon(postcode)))continue;
          // Street/address matches must name the requested street. Do not take a generic POI
          // e.g. a similarly named housing zone returned before the real château.
          const addr=p._type==="address"&&(p.type==="housenumber"||p.type==="street")&&exactLabel(p.name,term,city);
          const poi=p._type==="poi"&&exactLabel(p.name,term,city)&&!entries(p.category).some(v=>/zone d habitation|lieu dit habite/.test(canon(v)));
          if(!addr&&!poi)continue;
          const pin=readPin({lat:coords[1],lng:coords[0]});
          if(pin&&inFrance(pin))found.push(pin);
        }
        if(found.length&&found.every(p=>nearby(p,found[0])))return verified(found[0],"ign");
        if(found.length>1)return needsReview;
      }
    }catch{/* No exact match: try configured fallback. */}
  }
  if(options.key){
    // Prefer the entrance/venue POI to the midpoint of a street. A street-only
    // result must not be mistaken for a known venue such as Fortezza Nuova.
    const civic=street.match(/(?:^\s*(\d+[a-z]?)\s+|[,\s](\d+[a-z]?)\s*$)/i);
    const houseNumber=civic?.[1]||civic?.[2]||"";
    const streetName=houseNumber
      ? street.replace(new RegExp("^"+houseNumber+"\\s+|[,\\s]"+houseNumber+"$","i"),"").trim() : "";
    const lookup = async (kind:"venue"|"building", label:string) => {
      const query=[label,postcode,city].filter(Boolean).join(" ");
      const params=new URLSearchParams({text:query,filter:"countrycode:"+cc,limit:"8",format:"json",apiKey:options.key!});
      try{
        const response=await request("https://api.geoapify.com/v1/geocode/search?"+params,{signal:AbortSignal.timeout(4500),redirect:"error"});
        if(!response.ok)return {state:"none"} as const;
        const data=await response.json();
        const found:Pin[]=[];
        for(const f of Array.isArray(data?.results)?data.results:[]){
          if(f?.country_code!==cc||!areaMatches([f.city,f.town,f.village,f.municipality],city))continue;
          if(postcode&&canon(f.postcode)!==canon(postcode))continue;
          if(!(Number(f.rank?.confidence)>=0.8))continue;
          const matches=kind==="venue"
            ? ["amenity","building"].includes(f.result_type)&&exactLabel([f.name,f.address_line1],label,city)
            : ["building","amenity"].includes(f.result_type)&&canon(f.housenumber)===canon(houseNumber)&&exactLabel(f.street,streetName,city);
          if(!matches)continue;
          const pin=readPin(f);
          if(pin)found.push(pin);
        }
        if(!found.length)return {state:"none"} as const;
        if(!found.every(p=>nearby(p,found[0])))return {state:"ambiguous"} as const;
        return {state:"match",pin:found[0]} as const;
      }catch{return {state:"none"} as const;}
    };
    if(venue&&part(venue).length>=4){
      const match=await lookup("venue",venue);
      if(match.state==="match")return verified(match.pin,"geoapify");
      if(match.state==="ambiguous")return needsReview;
    }
    if(houseNumber&&streetName){
      const match=await lookup("building",street);
      if(match.state==="match")return verified(match.pin,"geoapify");
    }
  }
  return sourceFallback||needsReview;
}
