#!/usr/bin/env python3
"""JARVIS Fashion This-or-That Shorts using licensed real outfit photography."""
import json, os, pathlib, random, subprocess, time, urllib.parse, urllib.request, html, re
from PIL import Image, ImageDraw, ImageFont

W,H,FPS=576,1024,24
INTRO_SECONDS=2.0
ROUND_SECONDS=3.85
TRANSITION_SECONDS=0.15
ROUND_COUNT=10
DURATION=INTRO_SECONDS+ROUND_COUNT*ROUND_SECONDS-(ROUND_COUNT*TRANSITION_SECONDS)
WORK=pathlib.Path("fashion_work"); OUT=pathlib.Path("out")
TG=os.getenv("TELEGRAM_BOT_TOKEN","").strip(); CHAT=os.getenv("TELEGRAM_CHAT_ID","").strip()
YT_ID=os.getenv("YOUTUBE_CLIENT_ID","").strip(); YT_SECRET=os.getenv("YOUTUBE_CLIENT_SECRET","").strip(); YT_REFRESH=os.getenv("YOUTUBE_REFRESH_TOKEN","").strip()
BRAND=os.getenv("FASHION_BRAND","JARVIS FASHION").strip()[:28]
ENABLE_EXPERIMENTAL_MOTION=os.getenv("ENABLE_EXPERIMENTAL_MOTION","false").lower() in ("1","true","yes")
MOTION_MODE="static"
EMOJI_CLUSTER=os.getenv("FASHION_EMOJI_CLUSTER","😜😉🫶🎀").strip()
ADD_JARVIS_HASHTAG=os.getenv("FASHION_ADD_JARVIS_HASHTAG","false").lower() in ("1","true","yes")
CAPTION_LAYOUT={"motion_mode":MOTION_MODE,"experimental_motion":ENABLE_EXPERIMENTAL_MOTION}
def normalize_commons_license(value):
 lic=html.unescape(str(value or "")).lower().strip()
 # Reject non-commercial variants before the broader CC BY match.
 if re.search(r"\bby-nc(?:-sa)?\b|non.?commercial",lic):
  return "noncommercial"
 if "by-sa" in lic or "attribution-sharealike" in lic:
  return "by-sa"
 if re.search(r"\bcc by(?:\s|$)",lic):
  return "by"
 if "cc0" in lic:
  return "cc0"
 if "public domain" in lic or "pdm" in lic:
  return "pdm"
 return lic
FALLBACK_LAYERS=(
 "Openverse: aesthetic-specific",
 "Openverse: broad street-style photography",
 "Commons: aesthetic-specific",
 "Commons: garment combination",
 "Commons: top-and-bottom combination",
 "Commons: full-body outfit photography",
 "Commons: everyday street-style photography",
 "Library of Congress: aesthetic-specific",
 "Library of Congress: street-style clothing photography",
 "Library of Congress: people wearing everyday clothing",
)
USED_PHOTOS=set()
PHOTO_CREDITS=[]
OPENVERSE_LAST_REQUEST=0.0
OPENVERSE_DISABLED=False
OPENVERSE_SEARCH_CACHE={}
PINTEREST_PIN_CACHE=None
PINTEREST_PIN_CACHE_LOADED=False
OPENVERSE_PAGE_SIZE=20  # Anonymous Openverse API requests are limited to 20 results per page.
COMMONS_SEARCH_CACHE={}
LOC_SEARCH_CACHE={}
COMMONS_DETAIL_CACHE={}
COMMONS_RATE_LIMITED=False
AGES=["12","13","14","15","16","17","18+"]
PALETTES=[("#f5c7d9","#d9c9f7"),("#c9dff4","#eac8e8"),("#f4d4bd","#d7d8f5"),("#cce9df","#f0d2e5"),("#e8d5f5","#c9e5f1")]
STYLES=[
("soft academia","knit cardigan","pleated skirt"),("dark academia","tailored blazer","wide-leg trousers"),
("sporty pastel","zip hoodie","wide joggers"),("streetwear","oversized sweatshirt","cargo trousers"),
("coquette","ribbon blouse","pleated skirt"),("grunge","layered flannel","distressed denim"),
("summer clean","linen shirt","tailored shorts"),("preppy","striped polo","straight trousers"),
("cozy layers","soft sweater","straight jeans"),("minimalist chic","neutral top","wide-leg pants"),
("cottagecore","floral blouse","flowing skirt"),("goth","black layered top","dark long skirt"),
("emo","graphic band tee","black skinny jeans"),("y2k","fitted baby tee","low-rise cargo pants"),
("old money","knit polo","tailored trousers"),("skater","loose graphic tee","baggy jeans"),
("techwear","utility jacket","tapered cargo pants"),("balletcore","wrap cardigan","soft skirt"),
("indie sleaze","leather jacket","dark denim"),("vintage denim","denim jacket","straight jeans"),
("casual chic","structured shirt","tailored pants"),("varsity","letterman jacket","relaxed jeans"),
("boho","embroidered blouse","wide-leg trousers"),("punk","checked overshirt","ripped black jeans"),
("classic casual","crewneck sweater","straight jeans"),("denim casual","denim jacket","straight jeans"),
("athleisure","zip-up jacket","joggers"),("monochrome","black fitted top","wide-leg trousers"),
("retro casual","graphic tee","high-waist jeans"),("soft girl","pastel cardigan","pleated skirt"),
("urban casual","oversized hoodie","cargo pants"),("smart casual","button-up shirt","tailored trousers"),
("summer streetwear","graphic tee","cargo shorts"),("layered streetwear","oversized jacket","baggy jeans"),
("romantic casual","floral blouse","midi skirt"),("classic preppy","knit vest","pleated trousers")]
COLORS=["#f2c6d5","#b8cde5","#d7c8ed","#e6d7bf","#b8d9cd","#d7aeb7","#c4c4d8","#f0d8a9","#8ea8c8","#d4b8a5"]

def log(*a): print(*a,flush=True)
def run(args,timeout=240):
 p=subprocess.run(args,text=True,capture_output=True,timeout=timeout)
 if p.returncode: raise RuntimeError((p.stderr or p.stdout)[-1800:])
 return p.stdout
def font(n,b=False):
 p="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if b else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
 return ImageFont.truetype(p,n) if pathlib.Path(p).exists() else ImageFont.load_default()
def rgb(h): return tuple(bytes.fromhex(h.lstrip("#")))
def bg(size,a,b):
 im=Image.new("RGB",size); d=ImageDraw.Draw(im); ca,cb=rgb(a),rgb(b)
 for y in range(size[1]):
  t=y/max(1,size[1]-1); d.line((0,y,size[0],y),fill=tuple(int(ca[k]*(1-t)+cb[k]*t) for k in range(3)))
 return im.convert("RGBA")
def sparkles(im,seed,n):
 r=random.Random(seed); d=ImageDraw.Draw(im,"RGBA")
 for _ in range(n):
  x,y=r.randrange(W),r.randrange(H); z=r.choice([1,1,2,3])
  d.ellipse((x-z,y-z,x+z,y+z),fill=(255,255,255,r.randrange(100,230)))
  if z>1: d.line((x-5,y,x+5,y),fill=(255,255,255,130)); d.line((x,y-5,x,y+5),fill=(255,255,255,130))
# Wikimedia Commons is queried directly: no API key, account, or paid service.
# Each option gets its own style-specific search and every accepted image is unique.
def real_outfit_photo(seed,style,top_name,bottom_name):
 global OPENVERSE_LAST_REQUEST, OPENVERSE_DISABLED, COMMONS_RATE_LIMITED
 from io import BytesIO
 style_terms={
  "soft academia":["cardigan outfit","pleated skirt fashion","academic preppy clothing"],
  "dark academia":["tweed blazer outfit","dark academic clothing","tailored vintage fashion"],
  "sporty pastel":["pastel sportswear outfit","athleisure hoodie joggers","pastel activewear clothing"],
  "streetwear":["streetwear outfit full body","oversized sweatshirt cargo pants","urban fashion clothing"],
  "coquette":["coquette outfit bow ribbon clothing","feminine lace blouse skirt","pastel bow fashion outfit"],
  "grunge":["grunge fashion outfit clothing","plaid flannel jeans outfit","alternative layered clothing"],
  "summer clean":["linen summer outfit clothing","minimal summer shirt shorts outfit","summer casual fashion"],
  "preppy":["preppy fashion outfit clothing","polo shirt trousers outfit","college style clothing full body"],
  "cozy layers":["knit sweater jeans outfit","cardigan layered clothing","cozy winter fashion outfit"],
  "minimalist chic":["minimalist neutral outfit clothing","monochrome fashion full body","simple tailored outfit"],
  "cottagecore":["cottagecore floral outfit clothing","prairie dress fashion","embroidered blouse skirt outfit"],
  "goth":["goth fashion outfit clothing","gothic black layered outfit","dark alternative street fashion"],
  "emo":["emo fashion outfit clothing","scene alternative outfit","emo street style clothing"],
  "y2k":["Y2K 2000s fashion outfit clothing","baby tee cargo pants outfit","2000s street fashion"],
  "old money":["classic tailored outfit clothing","quiet luxury fashion outfit","knit polo tailored trousers"],
  "skater":["skater fashion outfit clothing","skateboarding streetwear outfit","baggy jeans graphic tee outfit"],
  "techwear":["techwear streetwear outfit","utility fashion clothing","functional utility wear","technical jacket cargo pants"],
  "balletcore":["balletcore fashion outfit clothing","wrap cardigan skirt outfit","ballet inspired street fashion"],
  "indie sleaze":["indie sleaze fashion outfit clothing","leather jacket denim outfit","indie rock street style"],
  "vintage denim":["vintage denim outfit clothing","denim jacket jeans fashion","vintage jeans street style"],
  "casual chic":["casual chic outfit clothing","smart casual tailored fashion","structured shirt trousers outfit"],
  "varsity":["varsity jacket outfit clothing","letterman jacket jeans fashion","college streetwear outfit"],
  "boho":["bohemian fashion outfit clothing","embroidered blouse boho outfit","boho flowing skirt fashion"],
  "punk":["punk fashion outfit clothing","punk street style outfit","checked overshirt alternative fashion"],
  "classic casual":["classic casual outfit","crewneck sweater jeans outfit","everyday fashion clothing"],
  "denim casual":["denim jacket jeans outfit","denim street style clothing","casual denim fashion"],
  "athleisure":["athleisure outfit clothing","zip jacket joggers fashion","sportswear casual outfit"],
  "monochrome":["monochrome outfit fashion","black neutral clothing outfit","minimal black street style"],
  "retro casual":["retro graphic tee jeans outfit","vintage casual clothing","retro street fashion"],
  "soft girl":["soft girl pastel outfit","pastel cardigan skirt fashion","cute pastel clothing outfit"],
  "urban casual":["urban casual streetwear outfit","oversized hoodie cargo pants","everyday street style"],
  "smart casual":["smart casual outfit clothing","button-up shirt trousers fashion","tailored casual wear"],
  "summer streetwear":["summer streetwear outfit","graphic tee cargo shorts","warm weather urban fashion"],
  "layered streetwear":["layered streetwear outfit","oversized jacket baggy jeans","urban layered clothing"],
  "romantic casual":["romantic floral blouse outfit","midi skirt fashion clothing","soft feminine casual style"],
  "classic preppy":["classic preppy outfit","knit vest pleated trousers","college casual fashion"]
 }
 # Keep several targeted variants for the fallback providers. Openverse gets
 # two paced requests per style; Commons and LoC get additional targeted searches.
 queries=style_terms.get(style,[f"{style} fashion outfit clothing"])
 garment_queries=[
  f"{style} {top_name} {bottom_name} outfit",
  f"{top_name} {bottom_name} fashion outfit",
  f"{style} full body clothing outfit",
 ]
 # Search the named aesthetic first, then broaden to real people wearing
 # complete everyday outfits. The final on-screen label is inferred from
 # each accepted photo's own metadata, not inherited from the failed query.
 broad_fallback_queries=[
  "street style fashion full body outfit photograph",
  "everyday casual outfit full length clothing photo",
  "fashion outfit people wearing clothes full body",
  "casual street fashion clothing portrait full length",
  "people wearing casual clothes full length",
  "street fashion portrait full body",
  "fashion model street clothes full length",
  "everyday outfit people clothing",
 ]
 queries=list(dict.fromkeys(queries+garment_queries))[:4]
 openverse_query=queries[0]
 # Ten bounded fallback layers across three independently operated public indexes.
 # The ladder broadens search wording gradually; it never relaxes license checks.
 commons_queries=list(dict.fromkeys(queries[:1]+garment_queries[:2]+broad_fallback_queries[:2]))
 loc_queries=list(dict.fromkeys(queries[:1]+[
  "street style clothing full length photograph",
  "people wearing everyday clothes full body photograph",
 ]))[:3]
 log("[fashion] 10-layer fallback ladder: "+" -> ".join(FALLBACK_LAYERS))
 # Two bounded Openverse queries per style: first the aesthetic, then a broad
 # street-style pool cached and reused to supply distinct options.
 headers={"User-Agent":"JARVISFashion/3.0 (https://github.com/damionbot/jarvis-telegram-webhook; fashion-short-generator)"}
 blocked=re.compile(r"underwear|lingerie|bikini|swimwear|nude|nudity|costume|cosplay|logo|brand advertisement|concert|live performance|stage performer|music festival|shoe store|footwear store|sneaker store|retail|product photo|product shot|flat lay|still life|headshot|close-up|fashion illustration|fashion sketch|vector art|drawing|painting|mannequin|doll|render|motorcycle|motorbike|vehicle|car show|sports match|football|basketball|wrestling",re.I)
 outfit_cues=re.compile(r"outfit|clothing|clothes|wearing|wear|attire|wardrobe|full body|full-length|dress|shirt|blouse|skirt|trousers|pants|jeans|jacket|sweater|cardigan|coat|suit|apparel|garment|jumper|hoodie|flannel|denim|shorts|polo|knitwear|uniform|fashion|streetwear|sportswear|activewear|look",re.I)
 person_cues=re.compile(r"person|people|woman|women|man|men|model|portrait|street style|street fashion",re.I)
 license_ok={"cc0","pdm","by","by-sa","cc-by","cc-by-sa","public domain"}
 seen=set()
 def label_from_photo(text_blob):
  t=text_blob.lower()
  if re.search(r"denim|jeans",t): return "Denim Look"
  if re.search(r"hoodie|sweatshirt|streetwear|cargo|skater",t): return "Streetwear"
  if re.search(r"floral|flower|embroider|prairie|boho",t): return "Soft Floral"
  if re.search(r"sport|athletic|activewear|jogger",t): return "Sporty Style"
  if re.search(r"blazer|tailored|suit|polo|trousers",t): return "Smart Casual"
  if re.search(r"sweater|knit|cardigan|jumper",t): return "Cozy Layers"
  if re.search(r"black|monochrome|gothic|punk",t): return "Dark Style"
  if re.search(r"dress|skirt",t): return "Dressy Casual"
  return "Casual Style"
 def usable_photo(image_url,title,description,license_name,author,page_url,width,height,mime,source,broad_search=False):
  text_blob=(title+" "+description).lower()
  if blocked.search(text_blob): return None
  # For broad fallback searches, a person/model cue is acceptable because the
  # query itself explicitly asks for a full-body outfit photograph.
  if not outfit_cues.search(text_blob) and not (broad_search and person_cues.search(text_blob)): return None
  permission_basis = license_name.lower().strip()
  if permission_basis not in license_ok and permission_basis != "user-confirmed-permission": return None
  if mime and mime not in ("image/jpeg","image/png","image/webp"): return None
  # Slightly relaxed dimensions: retain usable full-body portrait photographs.
  if width<320 or height<240 or height/max(1,width)<0.32 or height/max(1,width)>4.2: return None
  if not image_url or image_url in USED_PHOTOS or image_url in seen: return None
  seen.add(image_url)
  try:
   req=urllib.request.Request(image_url,headers=headers)
   with urllib.request.urlopen(req,timeout=22) as response: raw=response.read()
   photo=Image.open(BytesIO(raw)).convert("RGB")
   if photo.width<360 or photo.height<240: return None
   sample=photo.resize((96,96)).convert("L")
   if sample.getextrema()[1]-sample.getextrema()[0]<18: return None
   USED_PHOTOS.add(image_url)
   credit_label = "user-confirmed reuse permission" if permission_basis == "user-confirmed-permission" else license_name
   PHOTO_CREDITS.append(f"{author or 'Unknown author'} — {title}: {page_url} ({credit_label})")
   actual_label=label_from_photo(text_blob)
   log(f"[fashion] accepted {source} photo as {actual_label}: {title} ({photo.width}x{photo.height}, {license_name})")
   return photo,actual_label
  except Exception as e:
   log(f"[fashion] rejected {source} image:",title,type(e).__name__,str(e)[:100])
   return None
 # Pinterest is first-choice, restricted to Pins the account owns and explicitly cleared with #jarvisreuse.
 global PINTEREST_PIN_CACHE, PINTEREST_PIN_CACHE_LOADED
 pinterest_token = os.getenv("PINTEREST_ACCESS_TOKEN", "").strip()
 if pinterest_token:
  try:
   if not PINTEREST_PIN_CACHE_LOADED:
    pin_headers = {"Authorization": f"Bearer {pinterest_token}", "Accept": "application/json", **headers}
    pin_params = urllib.parse.urlencode({"pin_filter": "exclude_repins", "page_size": 100})
    pin_req = urllib.request.Request("https://api.pinterest.com/v5/pins?" + pin_params, headers=pin_headers)
    with urllib.request.urlopen(pin_req, timeout=18) as response:
     pin_payload = json.loads(response.read())
    PINTEREST_PIN_CACHE = pin_payload.get("items") or []
    PINTEREST_PIN_CACHE_LOADED = True
    log(f"[fashion] Pinterest returned {len(PINTEREST_PIN_CACHE)} owned Pin candidates")
   eligible = []
   style_words = set(re.findall(r"[a-z0-9]+", style.lower()))
   for pin in PINTEREST_PIN_CACHE or []:
    if not pin.get("is_owner", False):
     continue
    text_meta = " ".join(str(pin.get(k) or "") for k in ("title", "description", "alt_text"))
    if "#jarvisreuse" not in text_meta.lower():
     continue
    media = pin.get("media") or {}
    if media.get("media_type") != "image":
     continue
    variants = [v for v in (media.get("images") or {}).values() if isinstance(v, dict) and v.get("url")]
    if not variants:
     continue
    best = max(variants, key=lambda v: int(v.get("width") or 0) * int(v.get("height") or 0))
    metadata = (text_meta + " " + str(pin.get("link") or "")).lower()
    score = sum(1 for word in style_words if len(word) > 2 and word in metadata)
    eligible.append((score, pin, best, text_meta))
   eligible.sort(key=lambda item: item[0], reverse=True)
   for score, pin, variant, text_meta in eligible:
    pin_id = str(pin.get("id") or "")
    photo = usable_photo(
     str(variant.get("url") or ""),
     html.unescape(str(pin.get("title") or "Pinterest outfit")),
     html.unescape(text_meta),
     "user-confirmed-permission",
     str((pin.get("board_owner") or {}).get("username") or "Pinterest account owner"),
     f"https://www.pinterest.com/pin/{pin_id}/" if pin_id else "https://www.pinterest.com/",
     int(variant.get("width") or 0), int(variant.get("height") or 0),
     "image/jpeg", "Pinterest", broad_search=True
    )
    if photo is not None:
     log(f"[fashion] accepted Pinterest image for {style} (match score={score})")
     return photo
   log(f"[fashion] no owned, #jarvisreuse-cleared Pinterest image matched {style}; using existing fallbacks")
  except Exception as e:
   log("[fashion] Pinterest source unavailable; continuing with existing providers:", type(e).__name__, str(e)[:160])
 else:
  log("[fashion] Pinterest token not configured; continuing with existing providers")

 # Openverse is the primary multi-provider search: anonymous access, no account or API key.
 # Its index aggregates openly licensed images from multiple repositories.
 openverse_seen=0
 openverse_queries=list(dict.fromkeys([openverse_query, broad_fallback_queries[0]]))
 for query in openverse_queries:
  if OPENVERSE_DISABLED and query not in OPENVERSE_SEARCH_CACHE:
   continue
  try:
   if query in OPENVERSE_SEARCH_CACHE:
    payload=OPENVERSE_SEARCH_CACHE[query]
   else:
    params=urllib.parse.urlencode({"q":query,"page_size":OPENVERSE_PAGE_SIZE,"license_type":"all","category":"photograph","mature":"false"})
    # Pace unique anonymous Openverse requests; cached broad searches are reused
    # across styles so one successful result pool can supply many unique options.
    wait=max(0.0,5.0-(time.monotonic()-OPENVERSE_LAST_REQUEST))
    if wait: time.sleep(wait)
    req=urllib.request.Request("https://api.openverse.org/v1/images/?"+params,headers=headers)
    OPENVERSE_LAST_REQUEST=time.monotonic()
    with urllib.request.urlopen(req,timeout=15) as response: payload=json.loads(response.read())
    OPENVERSE_SEARCH_CACHE[query]=payload
   results=payload.get("results") or []
   openverse_seen+=len(results)
   log(f"[fashion] Openverse returned {len(results)} photo results for {query}")
   for item in results:
    lic=str(item.get("license") or "").lower().strip()
    if lic not in license_ok: continue
    title=html.unescape(str(item.get("title") or ""))
    tags=item.get("tags") or []
    tag_text=" ".join(str(t.get("name","") if isinstance(t,dict) else t) for t in tags)
    description=html.unescape(str(item.get("description") or ""))+" "+tag_text
    thumb=item.get("thumbnail") or item.get("url") or ""
    # The Openverse thumbnail proxy is more reliable than hotlinking a source server.
    if thumb and "/thumb/" in thumb and "?" not in thumb: thumb += "?full_size=true"
    photo=usable_photo(
     thumb,title,description,lic,str(item.get("creator") or ""),
     str(item.get("foreign_landing_url") or item.get("detail_url") or ""),
     int(item.get("width") or 0),int(item.get("height") or 0),
     "image/jpeg", "Openverse", broad_search=query in broad_fallback_queries
    )
    if photo is not None: return photo
  except Exception as e:
   log("[fashion] Openverse search unavailable:",query,type(e).__name__,str(e)[:120])
   if isinstance(e,urllib.error.HTTPError) and e.code==429:
    OPENVERSE_DISABLED=True
    log("[fashion] Openverse rate limit reached; disabling it for this render and continuing with Commons.")
    break
 log(f"[fashion] Openverse had no accepted photo for {style}; results_seen={openverse_seen}; moving to Commons fallback")
 # Commons remains a secondary fallback, but searches are broad and are no longer the only provider.
 commons_seen=0
 for query in commons_queries:
  params=urllib.parse.urlencode({"action":"query","list":"search","srsearch":query,"srnamespace":6,"srlimit":50,"format":"json"})
  if COMMONS_RATE_LIMITED and query not in COMMONS_SEARCH_CACHE:
   log("[fashion] Commons is rate-limited; using only already-cached results for this style.")
   break
  try:
   if query in COMMONS_SEARCH_CACHE:
    payload=COMMONS_SEARCH_CACHE[query]
   else:
    req=urllib.request.Request("https://commons.wikimedia.org/w/api.php?"+params,headers=headers)
    with urllib.request.urlopen(req,timeout=12) as response: payload=json.loads(response.read())
    COMMONS_SEARCH_CACHE[query]=payload
   titles=[x.get("title","") for x in (payload.get("query") or {}).get("search",[]) if x.get("title")]
   for offset in range(0,len(titles),35):
    batch=titles[offset:offset+35]
    cache_key="|".join(batch)
    if cache_key in COMMONS_DETAIL_CACHE:
     detail_payload=COMMONS_DETAIL_CACHE[cache_key]
    else:
     detail=urllib.parse.urlencode({"action":"query","titles":cache_key,"prop":"imageinfo","iiprop":"url|size|mime|extmetadata","iiurlwidth":1600,"format":"json"})
     # POST avoids URL-length limits for batched Commons metadata requests.
     detail_req=urllib.request.Request(
      "https://commons.wikimedia.org/w/api.php",
      data=detail.encode(),
      headers={**headers,"Content-Type":"application/x-www-form-urlencoded"}
     )
     with urllib.request.urlopen(detail_req,timeout=12) as response:
      detail_payload=json.loads(response.read())
     COMMONS_DETAIL_CACHE[cache_key]=detail_payload
    for page in (detail_payload.get("query") or {}).get("pages",{}).values():
     info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata") or {}
     raw_license=html.unescape((meta.get("LicenseShortName") or {}).get("value","")).strip()
     normalized=normalize_commons_license(raw_license)
     if normalized not in license_ok: continue
     title=page.get("title","")
     description=html.unescape(re.sub("<[^>]+>"," ",(meta.get("ImageDescription") or {}).get("value","")))
     image_url=info.get("thumburl") or info.get("url") or ""
     page_url=info.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/"+urllib.parse.quote(title.replace(" ","_")))
     photo=usable_photo(image_url,title,description,normalized,
      html.unescape(re.sub("<[^>]+>"," ",(meta.get("Artist") or {}).get("value","Unknown author"))).strip(),
      page_url,int(info.get("width") or 0),int(info.get("height") or 0),info.get("mime",""),"Commons",
     broad_search=True)
     if photo is not None: return photo
     commons_seen+=1
  except Exception as e:
   log("[fashion] Commons fallback unavailable:",query,type(e).__name__,str(e)[:100])
   if isinstance(e,urllib.error.HTTPError) and e.code==429:
    COMMONS_RATE_LIMITED=True
    log("[fashion] Commons rate limit reached; stopping new Commons requests for the rest of this render.")
    break
 log(f"[fashion] no suitable licensed real outfit photo for {style}; Openverse results={openverse_seen}; Commons candidates={commons_seen}")
 # Library of Congress is the final public-domain-only recovery tier. Its API
 # needs no key; bounded requests and strict rights checks keep it safe to use.
 loc_seen=0
 for query in loc_queries:
  params=urllib.parse.urlencode({"q":query,"fo":"json","c":25,"at":"results"})
  try:
   if query in LOC_SEARCH_CACHE:
    payload=LOC_SEARCH_CACHE[query]
   else:
    req=urllib.request.Request("https://www.loc.gov/photos/?"+params,headers=headers)
    with urllib.request.urlopen(req,timeout=12) as response: payload=json.loads(response.read())
    LOC_SEARCH_CACHE[query]=payload
   results=payload.get("results") or []
   loc_seen+=len(results)
   for item in results:
    rights=" ".join(str(item.get(k) or "") for k in ("rights","rights_information","rights_advisory")).lower()
    if not any(term in rights for term in ("public domain","cc0","creative commons zero")):
     continue
    images=item.get("image_url") or []
    if isinstance(images,str):
     image_url=images if images.startswith("http") else ""
    elif isinstance(images,dict):
     image_url=next((u for u in reversed(list(images.values())) if isinstance(u,str) and u.startswith("http")), "")
    else:
     image_url=next((u for u in reversed(images) if isinstance(u,str) and u.startswith("http")), "")
    if not image_url: continue
    title=html.unescape(str(item.get("title") or ""))
    description=html.unescape(str(item.get("description") or ""))
    page_url=str(item.get("url") or item.get("id") or "https://www.loc.gov/")
    # LOC's photo endpoint provides image dimensions inconsistently; the actual
    # downloaded image is still checked by usable_photo before acceptance.
    photo=usable_photo(image_url,title,description,"pdm",
     str(item.get("contributor") or "Library of Congress"),page_url,
     1600,1200,"image/jpeg","Library of Congress",
     broad_search=query in broad_fallback_queries or query in loc_queries[1:])
    if photo is not None: return photo
  except Exception as e:
   log("[fashion] Library of Congress fallback unavailable:",query,type(e).__name__,str(e)[:100])
   if isinstance(e,urllib.error.HTTPError) and e.code==429:
    log("[fashion] Library of Congress rate limit reached; skipping this provider for this style.")
    break
 log(f"[fashion] Library of Congress candidates={loc_seen}; no acceptable image for {style}")
 return None

def option_slug(value):
 return re.sub(r"[^a-z0-9]+","",str(value).lower()) or "style"
def build_description(option_a,option_b,category_noun="outfits",emoji_cluster=None,add_brand=None):
 emoji=EMOJI_CLUSTER if emoji_cluster is None else emoji_cluster
 brand=ADD_JARVIS_HASHTAG if add_brand is None else bool(add_brand)
 tags=[f"#{option_slug(option_a)}",f"#{option_slug(option_b)}","#aesthetic","#choose","#cute","#challenge"]
 if brand: tags.append("#jarvisfashion")
 return f"{option_a} or {option_b} what's your favourite {category_noun} {emoji} "+" ".join(tags)
def fit_label(text, max_width, start_size=22):
 label=str(text).strip().title()
 size=start_size
 measure=ImageDraw.Draw(Image.new("RGB",(1,1)))
 while size>8 and measure.textbbox((0,0),label,font=font(size,True))[2] > max_width: size-=1
 return label,font(size,True)
def choice_label_bounds(text, position):
 label,ft=fit_label(text,390,22)
 measure=ImageDraw.Draw(Image.new("RGB",(1,1)))
 bbox=measure.textbbox((0,0),label,font=ft,stroke_width=2)
 tw=bbox[2]-bbox[0]; th=bbox[3]-bbox[1]
 x=(540-tw)//2; y=position
 return (x-12,y-7,x+tw+12,y+th+7)
def draw_choice_label(draw, text, position):
 label,ft=fit_label(text,390,22)
 left,top,right,bottom=choice_label_bounds(text,position)
 draw.rounded_rectangle((left,top,right,bottom),12,fill=(255,250,246,225),outline=(65,48,60,220),width=2)
 draw.text(((540-(right-left-24))//2,position),label,font=ft,fill="#fffaf4",stroke_width=2,stroke_fill="#493b46")
def card(seed,style,top_name,bottom_name,c1,c2,palette,label_position="top"):
 result=real_outfit_photo(seed,style,top_name,bottom_name)
 if result is None:
  raise RuntimeError("No suitable licensed real outfit photo found. No drawn fallback or duplicate will be used.")
 photo,actual_label=result
 # Fit the full photograph so shoes and accessories remain visible.
 photo.thumbnail((510,330),Image.Resampling.LANCZOS)
 im=bg((540,405),*palette)
 d=ImageDraw.Draw(im,"RGBA")
 d.rounded_rectangle((7,7,533,398),24,fill=(255,255,255,185),outline=(255,255,255,240),width=3)
 x=(540-photo.width)//2; y=42+(330-photo.height)//2
 im.alpha_composite(photo.convert("RGBA"),(x,y))
 d=ImageDraw.Draw(im,"RGBA")
 draw_choice_label(d,actual_label,15 if label_position=="top" else 365)
 return im,actual_label
def intro(age,seed):
 a,b=PALETTES[seed%len(PALETTES)]; im=bg((W,H),a,b); sparkles(im,seed,120); d=ImageDraw.Draw(im,"RGBA")
 d.rounded_rectangle((32,345,544,660),38,fill=(255,255,255,88),outline=(255,255,255,190),width=3)
 d.text((288,420),"OUTFITS FOR",font=font(31,True),fill="white",anchor="mm",stroke_width=2,stroke_fill="#c58eb5")
 d.text((288,493),f"{age} YEAR OLDS",font=font(40,True),fill="white",anchor="mm",stroke_width=3,stroke_fill="#c58eb5")
 # Simple dress icon, drawn locally so no emoji font or external asset is required.
 d.polygon([(262,540),(278,532),(288,545),(298,532),(314,540),(307,575),(298,600),(278,600),(269,575)],fill=(255,255,255,235),outline=(194,126,169,255))
 d.line((278,532,288,545,298,532),fill=(194,126,169,255),width=2)
 d.text((288,625),"THIS OR THAT?",font=font(24,True),fill="white",anchor="mm",stroke_width=1,stroke_fill="#bd8bac")
 return im.convert("RGB")
def comparison(top,bottom,seed,n):
 a,b=PALETTES[seed%len(PALETTES)]; im=bg((W,H),a,b); sparkles(im,seed+n,52)
 im.alpha_composite(top.resize((540,405)).convert("RGBA"),(18,42))
 im.alpha_composite(bottom.resize((540,405)).convert("RGBA"),(18,577))
 d=ImageDraw.Draw(im,"RGBA")
 d.rounded_rectangle((0,476,W,548),8,fill=(245,143,190,242),outline=(255,255,255,230),width=2)
 d.text((288,512),"OR",font=font(42,True),fill="white",anchor="mm",stroke_width=2,stroke_fill="#c46d9c")
 stamp=Image.new("RGBA",(170,24),(0,0,0,0)); sd=ImageDraw.Draw(stamp); sd.text((85,12),BRAND,font=font(10,True),fill=(255,255,255,235),anchor="mm")
 stamp=stamp.rotate(90,expand=True); im.alpha_composite(stamp,(W-stamp.width-5,(H-stamp.height)//2))
 return im.convert("RGB")
def notify(msg):
 log("[Telegram]",msg)
 if TG and CHAT:
  data=urllib.parse.urlencode({"chat_id":CHAT,"text":msg}).encode()
  req=urllib.request.Request(f"https://api.telegram.org/bot{TG}/sendMessage",data=data)
  try: urllib.request.urlopen(req,timeout=25).read()
  except Exception as e: log("Telegram notice failed:",str(e)[:200])
def render(seed,age,pairs):
 if len(pairs)!=ROUND_COUNT: raise ValueError(f"Expected {ROUND_COUNT} comparison rounds, got {len(pairs)}")
 WORK.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
 scenes=[intro(age,seed)]+[comparison(a,b,seed,i) for i,(a,b) in enumerate(pairs,1)]
 durations=[INTRO_SECONDS]+[ROUND_SECONDS]*ROUND_COUNT; clips=[]
 for i,(im,dur) in enumerate(zip(scenes,durations)):
  png=WORK/f"scene_{i}.png"; mp4=WORK/f"scene_{i}.mp4"; im.save(png)
  vf=f"scale=576:1024:force_original_aspect_ratio=decrease,pad=576:1024:(ow-iw)/2:(oh-ih)/2,fps={FPS},format=yuv420p"
  run(["ffmpeg","-y","-hide_banner","-loglevel","error","-loop","1","-i",str(png),"-t",str(dur),"-vf",vf,"-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-crf","22",str(mp4)])
  clips.append(mp4)
 ins=[]; filt=[]
 for p in clips: ins+=["-i",str(p)]
 offset=INTRO_SECONDS-TRANSITION_SECONDS
 filt.append(f"[0:v][1:v]xfade=transition=fade:duration={TRANSITION_SECONDS}:offset={offset:.2f}[v1]")
 for i in range(2,len(clips)):
  offset+=ROUND_SECONDS-TRANSITION_SECONDS
  filt.append(f"[v{i-1}][{i}:v]xfade=transition=fade:duration={TRANSITION_SECONDS}:offset={offset:.2f}[v{i}]")
 out=OUT/"jarvis_fashion_this_or_that.mp4"
 run(["ffmpeg","-y","-hide_banner","-loglevel","error",*ins,"-filter_complex",";".join(filt),"-map",f"[v{len(clips)-1}]","-t",str(DURATION),"-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p","-movflags","+faststart",str(out)])
 return out
def upload(video,age,styles):
 if not (YT_ID and YT_SECRET and YT_REFRESH): raise RuntimeError("Missing YouTube OAuth secrets.")
 from google.oauth2.credentials import Credentials
 from google.auth.transport.requests import Request
 from googleapiclient.discovery import build
 from googleapiclient.http import MediaFileUpload
 creds=Credentials(None,refresh_token=YT_REFRESH,token_uri="https://oauth2.googleapis.com/token",client_id=YT_ID,client_secret=YT_SECRET,scopes=["https://www.googleapis.com/auth/youtube.upload"])
 creds.refresh(Request()); yt=build("youtube","v3",credentials=creds,cache_discovery=False)
 title=f"This or That? Outfit Edition 💗 | Ages {age}"
 desc="Photo credits / licenses:\n"+ "\n".join(PHOTO_CREDITS)+"\n\n"
 style_a=styles[0] if isinstance(styles[0],str) else styles[0][0]
 style_b=styles[1] if isinstance(styles[1],str) else styles[1][0]
 desc += build_description(style_a,style_b,category_noun="outfits")
 desc += " #shorts #thisorthat #outfitideas #fashion"
 tags=["this or that","outfit ideas","fashion","style challenge","outfit challenge","fashion shorts","aesthetic outfits","shorts"]
 body={"snippet":{"title":title[:100],"description":desc,"tags":tags,"categoryId":"22"},"status":{"privacyStatus":"private","selfDeclaredMadeForKids": False}}
 req=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(video),mimetype="video/mp4",chunksize=8*1024*1024,resumable=True),notifySubscribers=True)
 response=None
 while response is None:
  status,response=req.next_chunk()
  if status: log("[YouTube]",int(status.progress()*100),"%")
 return "https://www.youtube.com/watch?v="+response["id"]
def main():
 seed=int(time.time()) ^ random.SystemRandom().randint(1,2**30); rng=random.Random(seed); age=rng.choice(AGES)
 USED_PHOTOS.clear(); PHOTO_CREDITS.clear()
 styles_to_try=rng.sample(STYLES,len(STYLES)); selected=[]
 log(f"[fashion] age={age}; finding {ROUND_COUNT*2} unique real outfit photos from {len(styles_to_try)} style choices")
 for index,(style,top_name,bottom_name) in enumerate(styles_to_try):
  pal=PALETTES[rng.randrange(len(PALETTES))]; colors=rng.sample(COLORS,2)
  try:
   outfit_card,actual_label=card(seed+index,style,top_name,bottom_name,colors[0],colors[1],pal,"top")
   selected.append((actual_label,outfit_card))
   log(f"[fashion] selected photo label {len(selected)}/{ROUND_COUNT*2}: {actual_label}")
  except RuntimeError as e:
   log(f"[fashion] skipping unavailable style {style} and trying another: {str(e)[:140]}")
  if len(selected)>=ROUND_COUNT*2: break
 if len(selected)<ROUND_COUNT*2:
  raise RuntimeError(f"Only {len(selected)} of {ROUND_COUNT*2} unique real outfit photos were found across {len(styles_to_try)} style choices.")
 styles=[item[0] for item in selected]
 pairs=[(selected[i][1],selected[i+1][1]) for i in range(0,ROUND_COUNT*2,2)]
 video=render(seed,age,pairs)
 probe=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(video)]))
 duration=float(probe["format"]["duration"]); log(f"[fashion] rounds={len(pairs)}; unique_photos={len(USED_PHOTOS)}; duration={duration:.3f}s; photo_credits={len(PHOTO_CREDITS)}")
 if len(USED_PHOTOS)!=ROUND_COUNT*2: raise RuntimeError(f"Expected {ROUND_COUNT*2} unique outfit photos, got {len(USED_PHOTOS)}")
 if abs(duration-DURATION)>0.15: raise RuntimeError(f"Duration check failed: {duration:.3f}s")
 if os.getenv("FASHION_TEST_ONLY","false").lower() in ("1","true","yes"):
  log("[fashion] TEST-ONLY mode: render validated; upload skipped.")
  notify(f"🧪 JARVIS Fashion test render ready.\nAge category: {age}\nDuration: {duration:.1f}s. No upload was made.")
  return
 link=upload(video,age,styles)
 notify(f"💗 JARVIS Fashion Short uploaded privately for review!\nOpen YouTube Studio to add audio and approve it.\nAge category: {age}\nDuration: {duration:.1f}s\n{link}")
 log("[fashion] PRIVATE REVIEW UPLOAD SUCCESS",link)
if __name__=="__main__":
 try: main()
 except Exception as e:
  log("[fashion] FAILED",str(e)); notify("❌ JARVIS Fashion failed: "+str(e)[:600]); raise
