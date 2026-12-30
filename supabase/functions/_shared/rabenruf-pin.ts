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

// Source-checked venue points, not municipality centroids. Reuse only on an
// exact venue/address or a distinctive explicitly named venue in the title,
// with matching municipality/country/postcode and no conflicting address.
// Coordinates were checked against the linked venue/visitor source on 23–24 Dec 2026.
const knownVenues = [
  {
    "cc": "de",
    "cities": [
      "Bonn"
    ],
    "venue": [
      "Wald-Café Hotel-Restaurant"
    ],
    "address": "Am Rehsprung 35",
    "postcode": "53229",
    "lat": 50.74226,
    "lng": 7.16869,
    "source": "https://mapcarta.com/de/32942726",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Nossen"
    ],
    "venue": [
      "Klosterpark Altzella"
    ],
    "address": "Zellaer Strasse 10",
    "postcode": "01683",
    "lat": 51.0587736,
    "lng": 13.2746008,
    "source": "https://www.blutana.de/sehenswuerdigkeiten/Kloster%2Bund%2BKlosterpark%2BAltzella-Nossen-9428.html",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Kaiserslautern"
    ],
    "venue": [
      "Minigolf am Gelterswoog",
      "Minigolf Gelterswoog"
    ],
    "address": "Gelterswoog 5",
    "postcode": "67661",
    "lat": 49.39642,
    "lng": 7.69672,
    "source": "https://mapcarta.com/de/W95350128",
    "title": [
      "mittelaltermarkt am gelterswoog"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Berlin Spandau",
      "Berlin",
      "Berlin-Spandau",
      "Spandau"
    ],
    "venue": [
      "Zitadelle Spandau"
    ],
    "address": "Am Juliusturm 64",
    "postcode": "13599",
    "lat": 52.540999,
    "lng": 13.212722,
    "source": "https://www.burgenwelt.org/deutschland/spandau/burgenwelt-spandau-objektseite.pdf",
    "title": [
      "zitadelle spandau"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Pommersfelden"
    ],
    "venue": [
      "Schloss Weissenstein",
      "Schloss Weißenstein"
    ],
    "address": "Schloss 1",
    "postcode": "96178",
    "lat": 49.76323,
    "lng": 10.82104,
    "source": "https://www.alleburgen.de/bd.php?id=2656",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Großbeeren/Diedersdorf",
      "Diedersdorf",
      "Großbeeren",
      "Großbeeren OT Diedersdorf"
    ],
    "venue": [
      "Schloss Diedersdorf"
    ],
    "address": "Kirchplatz 5–6",
    "postcode": "14979",
    "lat": 52.33890152,
    "lng": 13.35299969,
    "source": "https://www.messeninfo.de/Veranstaltungsort-Schloss-Diedersdorf-Grossbeeren-ZS4322.html",
    "title": [
      "schloss diedersdorf"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Altlandsberg"
    ],
    "venue": [
      "Schlossgut Altlandsberg"
    ],
    "address": "Krummenseestrasse 1",
    "postcode": "15345",
    "lat": 52.5679,
    "lng": 13.72759,
    "source": "https://www.alleburgen.de/bd.php?id=32482",
    "title": [
      "schlossgut altlandsberg"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Falkenstein/Harz"
    ],
    "venue": [
      "Burg Falkenstein im Harz",
      "Burg Falkenstein",
      "Burg Falkenstein/Harz"
    ],
    "address": "Burg Falkenstein",
    "postcode": "06543",
    "lat": 51.682019,
    "lng": 11.26487,
    "source": "https://www.castle-finder.de/deutschland/sachsen-anhalt/burg-falkenstein-landkreis-harz/",
    "title": [
      "burg falkenstein"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Schrobenhausen",
      "Schrobenhausen-Sandizell",
      "Sandizell"
    ],
    "venue": [
      "Wasserschloss Sandizell",
      "Schloss Sandizell",
      "Wasserschloss"
    ],
    "address": "Schlossstrasse 4",
    "postcode": "86529",
    "lat": 48.58369,
    "lng": 11.17628,
    "source": "https://www.alleburgen.de/bd.php?id=4305",
    "title": [
      "wasserschloss sandizell",
      "schloss sandizell",
      "mittelalter spektakel sandizell",
      "mittelalterspektakel sandizell"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Rehling",
      "Rehling-Scherneck"
    ],
    "venue": [
      "Schloss Scherneck"
    ],
    "address": "Schloss Scherneck 1",
    "postcode": "86508",
    "lat": 48.47928,
    "lng": 10.92896,
    "source": "https://www.alleburgen.de/bd.php?id=1606",
    "title": [
      "schloss scherneck"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Gelsenkirchen"
    ],
    "venue": [
      "Schloss Horst"
    ],
    "address": "Turfstrasse 21",
    "postcode": "45899",
    "lat": 51.53645,
    "lng": 7.02622,
    "source": "https://www.alleburgen.de/bd.php?id=19645",
    "title": [
      "schloss horst"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Bad Meinberg",
      "Horn-Bad Meinberg",
      "Horn Bad Meinberg"
    ],
    "venue": [
      "Burg Horn",
      "Rund um die Burg Horn"
    ],
    "address": "Burgstrasse 13",
    "postcode": "32805",
    "lat": 51.873569894,
    "lng": 8.94249022,
    "source": "https://www.burgenundschloesser.de/nordrhein-westfalen/burg-horn/",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Oldenburg in Holstein"
    ],
    "venue": [
      "Oldenburger Wallmuseum"
    ],
    "address": "Professor-Struve-Weg 1",
    "postcode": "23758",
    "lat": 54.29761939,
    "lng": 10.88283911,
    "source": "https://www.wikidata.org/wiki/Q1648029",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Cuxhaven"
    ],
    "venue": [
      "Fort Kugelbake"
    ],
    "address": "Strandstrasse 80",
    "postcode": "27476",
    "lat": 53.89063889,
    "lng": 8.68066667,
    "source": "https://www.burgenwelt.org/deutschland/kugelbake/burgenwelt-kugelbake-objektseite.pdf",
    "title": [
      "fort kugelbake"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Altmannstein-Sandersdorf",
      "Altmannstein",
      "Sandersdorf"
    ],
    "venue": [
      "Schloss Sandersdorf"
    ],
    "address": "De Bassus-Strasse 1–3",
    "postcode": "93336",
    "lat": 48.90166,
    "lng": 11.60915,
    "source": "https://www.alleburgen.de/bd.php?id=4303",
    "title": [
      "schloss sandersdorf",
      "schlossfest sandersdorf"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Jerichow"
    ],
    "venue": [
      "Kloster Jerichow"
    ],
    "address": "Am Kloster 1",
    "postcode": "39319",
    "lat": 52.50241667,
    "lng": 12.01613889,
    "source": "https://www.outdooractive.com/en/poi/elbe-boerde-heide/jerichow-monastery-fascinating-and-imposing/45119422/",
    "title": [
      "kloster jerichow"
    ]
  },
  {
    "cc": "de",
    "cities": [
      "Burglengenfeld"
    ],
    "venue": [
      "Lanzenanger"
    ],
    "address": "Lanzenanger",
    "postcode": "93133",
    "lat": 49.20495,
    "lng": 12.0247,
    "source": "https://mapcarta.com/W173095020",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Dresden"
    ],
    "venue": [
      "Stallhof am Residenzschloss",
      "Stallhof"
    ],
    "address": "Schlossstrasse / Augustusstrasse",
    "postcode": "01067",
    "lat": 51.05250168,
    "lng": 13.73830032,
    "source": "https://www.messeninfo.de/Veranstaltungsort-Stallhof-Dresden-ZS6404.html",
    "title": [
      "im stallhof"
    ]
  },
  {
    "cc": "fr",
    "cities": [
      "Martailly-lès-Brancion"
    ],
    "venue": [
      "Château et village de Brancion"
    ],
    "address": "Site médiéval de Brancion",
    "postcode": "71700",
    "lat": 46.5473385,
    "lng": 4.7964906,
    "source": "https://www.tourismevertsvallons.com/detail-offre/sites-a-visiter/Ch%C3%A2teau-de-Brancion_PCUBOU071148019_140",
    "title": []
  },
  {
    "cc": "fr",
    "cities": [
      "Montpensier"
    ],
    "venue": [
      "Salle polyvalente et terrain communal"
    ],
    "address": "Rue de la Mairie",
    "postcode": "63260",
    "lat": 46.032571,
    "lng": 3.221234,
    "source": "https://www.terravolcana.com/agenda/fete-medievale-montpensier-fr-6848092/",
    "title": []
  },
  {
    "cc": "fr",
    "cities": [
      "Aranc"
    ],
    "venue": [
      "Seigneurie des Cornelles"
    ],
    "address": "1100 route de Montcornelles",
    "postcode": "01110",
    "lat": 46.005528,
    "lng": 5.533778,
    "source": "https://www.village-medieval.fr/decouvrir/visite-individuelle",
    "title": [
      "seigneurie des cornelles"
    ]
  },
  {
    "cc": "fr",
    "cities": [
      "Blaye"
    ],
    "venue": [
      "Prés du château médiéval"
    ],
    "address": "Rue Paul Raboutet",
    "postcode": "33390",
    "lat": 45.1313,
    "lng": -0.663,
    "source": "https://www.ccb-blaye.com/lieu/pres-du-chateau-medieval-rue-paul-raboutet-33390-blaye/",
    "title": []
  },
  {
    "cc": "ch",
    "cities": [
      "Winterthur"
    ],
    "venue": [
      "Eulachhallen"
    ],
    "address": "Wartstrasse 73",
    "postcode": "8400",
    "lat": 47.50346756,
    "lng": 8.71253681,
    "source": "https://api3.geo.admin.ch/",
    "title": []
  },
  {
    "cc": "ch",
    "cities": [
      "Wattwil"
    ],
    "venue": [
      "Markthalle Toggenburg"
    ],
    "address": "Austrasse 21",
    "postcode": "9630",
    "lat": 47.29359818,
    "lng": 9.0904398,
    "source": "https://api3.geo.admin.ch/",
    "title": []
  },
  {
    "cc": "fr",
    "cities": [
      "Le Vaudreuil"
    ],
    "venue": [
      "Parc des Aulnes"
    ],
    "address": "27 Rue Bernard Chédeville",
    "postcode": "27100",
    "lat": 49.254866,
    "lng": 1.201969,
    "source": "https://data.geopf.fr/geocodage/",
    "title": [
      "parc des aulnes"
    ]
  },
  {
    "cc": "fr",
    "cities": [
      "Neussargues-Moissac"
    ],
    "venue": [
      "Médiévales – Rue du château"
    ],
    "address": "1 Rue du Château",
    "postcode": "15170",
    "lat": 45.131573,
    "lng": 2.976415,
    "source": "https://www.hautesterrestourisme.fr/fr/fiche/fete-et-manifestation/les-medievales-de-neussargues-moissac-neussargues-moissac_TFO8056533/",
    "title": []
  },
  {
    "cc": "fr",
    "cities": [
      "Avignon"
    ],
    "venue": [
      "Centre de loisirs de la Barthelasse"
    ],
    "address": "8 chemin de la Barthelasse",
    "postcode": "84000",
    "lat": 43.956042,
    "lng": 4.80065,
    "source": "https://avignon-tourisme.com/offres/festival-medieval-de-la-rose-dor-avignon-fr-4143349/",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Büdingen"
    ],
    "venue": [
      "Burg Hofraite / Rosenhof",
      "Burg Hofraite",
      "Rosenhof"
    ],
    "address": "Industriestrasse",
    "postcode": "63654",
    "lat": 50.26972983,
    "lng": 9.11664249,
    "source": "https://burg-hofraite.de/verein/event/",
    "title": [
      "burg hofraite"
    ]
  },
  {
    "cc": "ch",
    "cities": [
      "Fischingen"
    ],
    "venue": [
      "Kloster Fischingen"
    ],
    "address": "Schulstrasse",
    "postcode": "8376",
    "lat": 47.4119,
    "lng": 8.96833,
    "source": "https://klosterfischingen.ch/",
    "title": [
      "kloster fischingen"
    ]
  },
  {
    "cc": "at",
    "cities": [
      "Pyhra",
      "Gattring-Raking"
    ],
    "venue": [
      "HandlHof"
    ],
    "address": "Racking 4",
    "postcode": "3143",
    "lat": 48.15862321,
    "lng": 15.74633492,
    "source": "https://srv.doris.at/solr/searchservice/search/adressen2/?q=Racking%204&wt=json2",
    "title": []
  },
  {
    "cc": "de",
    "cities": [
      "Greifenstein"
    ],
    "venue": [
      "Burg Greifenstein"
    ],
    "address": "Talstrasse 19",
    "postcode": "35753",
    "lat": 50.62079,
    "lng": 8.29418,
    "source": "https://burg-greifenstein.net/kontakt-anfahrt/",
    "title": [
      "burg greifenstein"
    ]
  }
] as const;
const venueNorm=(v:unknown)=>clean(v).normalize("NFD").replace(/\p{M}/gu,"").toLowerCase().replace(/ß/g,"ss").replace(/[^a-z0-9]+/g," ").trim();
function knownVenuePin(event:Data,cc:string,postcode:string,source?:Data):PinResult|null {
  const city=venueNorm(event.city), country=venueNorm(event.country);
  const venue=venueNorm(event.venue), address=venueNorm(event.address);
  const town=new Set(["",city,country,city+" "+country,country+" "+city,cc]);
  const title=venueNorm(event.name||source?.name);
  const matches=knownVenues.filter(row=>{
    const cities=row.cities.map(venueNorm);
    if(row.cc!==cc||!cities.includes(city)||postcode&&postcode!==row.postcode)return false;
    const names=row.venue.map(venueNorm);
    const genericVenue=town.has(venue)||["wasserschloss","schloss","burg","innenstadt","stadtzentrum","altstadt","ortsmitte"].includes(venue);
    const venueMatch=names.includes(venue)&&!genericVenue;
    if(!genericVenue&&!venueMatch)return false;
    const addr=venueNorm(row.address);
    const genericAddress=town.has(address)||address===row.postcode||address===row.postcode+" "+city||address===city+" "+row.postcode;
    const addrMatch=addr!==""&&(address===addr||cities.some(c=>[addr+" "+row.postcode+" "+c,addr+" "+c,addr+" "+row.postcode+" "+c+" "+country,addr+" "+c+" "+country].includes(address)));
    if(!genericAddress&&!addrMatch)return false;
    // Street without a number is not enough to identify a named attraction.
    const addressIdentifies=addrMatch&&/\d/.test(addr);
    const titleMatch=row.title.some(label=>(" "+title+" ").includes(" "+venueNorm(label)+" "));
    return venueMatch||addressIdentifies||titleMatch;
  });
  if(matches.length!==1)return null;
  return verified({lat:matches[0].lat,lng:matches[0].lng},"source");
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
    // DZT records describe venue-level points, not guaranteed entrances. A
    // source point may be a city centre: preserve only as explicitly approximate.
    if(pin&&provider==="open data germany"&&cc==="de"&&trusted.pin_status==="approximate"&&
       pin.lat>=47&&pin.lat<=55.2&&pin.lng>=5.5&&pin.lng<=15.6)
      sourceFallback=approximate(pin,"open-data-germany");
  }
  const known=knownVenuePin(event,cc,postcode,trusted&&!locationChanged(trusted,event)?trusted:undefined);
  if(known)return known;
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
