#!/usr/bin/env python3
"""JARVIS Fashion This-or-That Shorts; procedural artwork keeps the workflow free."""
import json, os, pathlib, random, subprocess, time, urllib.parse, urllib.request, html, re
from PIL import Image, ImageDraw, ImageFont

W,H,FPS=576,1024,24
INTRO_SECONDS=2.0
ROUND_SECONDS=3.15
TRANSITION_SECONDS=0.15
ROUND_COUNT=12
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
USED_PHOTOS=set()
PHOTO_CREDITS=[]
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
("boho","embroidered blouse","wide-leg trousers"),("punk","checked overshirt","ripped black jeans")]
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
 from io import BytesIO
 # Use Commons' list=search endpoint, then fetch image metadata in one batch.
 # generator=search returned empty page collections on some valid queries.
 style_terms={
  "soft academia":["cardigan fashion","pleated skirt outfit","preppy school fashion"],
  "dark academia":["tweed blazer fashion","brown academic outfit","tailored vintage fashion"],
  "sporty pastel":["pastel sportswear","athleisure outfit","hoodie joggers fashion"],
  "streetwear":["streetwear outfit","oversized hoodie fashion","cargo pants outfit"],
  "coquette":["ribbon fashion outfit","bow blouse outfit","lace pink dress","feminine pastel fashion"],
  "grunge":["grunge fashion outfit","plaid flannel outfit","distressed denim fashion"],
  "summer clean":["linen summer outfit","shirt shorts fashion","minimal summer clothing"],
  "preppy":["preppy fashion outfit","polo shirt outfit","college style clothing"],
  "cozy layers":["knit sweater outfit","cardigan jeans fashion","layered winter outfit"],
  "minimalist chic":["minimalist outfit fashion","neutral clothing outfit","monochrome fashion"],
  "cottagecore":["floral prairie dress","cottagecore outfit","embroidered blouse skirt"],
  "goth":["goth fashion outfit","black gothic clothing","gothic street style"],
  "emo":["emo fashion outfit","scene fashion clothing","alternative street style"],
  "y2k":["2000s fashion outfit","y2k clothing","baby tee cargo pants"],
  "old money":["classic tailored fashion","quiet luxury outfit","knit polo trousers"],
  "skater":["skate fashion outfit","skateboarding streetwear","baggy jeans outfit"],
  "techwear":["techwear outfit","utility jacket fashion","technical streetwear"],
  "balletcore":["balletcore outfit","wrap cardigan tulle skirt","ballet inspired fashion"],
  "indie sleaze":["indie fashion outfit","leather jacket street style","vintage rock fashion"],
  "vintage denim":["vintage denim outfit","denim jacket fashion","jeans street style"],
  "casual chic":["casual chic outfit","tailored trousers fashion","smart casual clothing"],
  "varsity":["varsity jacket outfit","letterman jacket fashion","college streetwear"],
  "boho":["bohemian fashion outfit","embroidered blouse outfit","boho maxi skirt"],
  "punk":["punk fashion outfit","punk street style","leather jacket fashion"],
 }
 queries=[f'"{style}" outfit',*style_terms.get(style,[]),f'{top_name} {bottom_name}',f'{top_name} fashion',f'{bottom_name} fashion']
 candidates_by_title={}
 headers={"User-Agent":"JARVISFashion/2.2 (https://github.com/damionbot/jarvis-telegram-webhook)"}
 for query in queries:
  params=urllib.parse.urlencode({
   "action":"query","list":"search","srsearch":query,"srnamespace":6,
   "srlimit":50,"format":"json"
  })
  req=urllib.request.Request("https://commons.wikimedia.org/w/api.php?"+params,headers=headers)
  try:
   with urllib.request.urlopen(req,timeout=25) as response:
    payload=json.loads(response.read())
   hits=(payload.get("query") or {}).get("search") or []
   titles=[hit.get("title","") for hit in hits if hit.get("title","")]
   for offset in range(0,len(titles),40):
    batch=titles[offset:offset+40]
    if not batch: continue
    detail=urllib.parse.urlencode({
     "action":"query","titles":"|".join(batch),"prop":"imageinfo",
     "iiprop":"url|size|mime|extmetadata","iiurlwidth":1600,"format":"json"
    })
    detail_req=urllib.request.Request("https://commons.wikimedia.org/w/api.php?"+detail,headers=headers)
    with urllib.request.urlopen(detail_req,timeout=25) as response:
     detail_payload=json.loads(response.read())
    for page in (detail_payload.get("query") or {}).get("pages",{}).values():
     candidates_by_title.setdefault(page.get("title",""),page)
  except Exception as e:
   log("[fashion] Commons search failed:",query,type(e).__name__,str(e)[:120])
 candidates=list(candidates_by_title.values())
 blocked=re.compile(r"underwear|lingerie|bikini|swimwear|nude|nudity|costume|cosplay|logo|brand advertisement|concert|live performance|stage performer|music festival|shoe store|footwear|sneaker store|retail|product photo|product shot|flat lay|still life|headshot|close-up",re.I)
 style_relevance={
  "soft academia":r"academia|academic|cardigan|pleated|preppy|knit|sweater",
  "dark academia":r"academia|academic|tweed|blazer|brown|vintage|tailored",
  "sporty pastel":r"sport|athlet|sportswear|jogging|tracksuit|athleisure|hoodie",
  "streetwear":r"streetwear|oversized|urban|cargo|hoodie|sneaker",
  "coquette":r"coquette|ribbon|bow|lace|pink|pastel|feminine",
  "grunge":r"grunge|flannel|plaid|distressed|denim|alternative",
  "summer clean":r"summer|linen|lightweight|shorts|resort",
  "preppy":r"preppy|polo|college|school|varsity|pleated",
  "cozy layers":r"knit|sweater|cardigan|layered|wool|jumper",
  "minimalist chic":r"minimal|neutral|monochrome|simple|tailored|clean",
  "cottagecore":r"cottagecore|floral|prairie|embroidered|romantic",
  "goth":r"goth|gothic|black|alternative|dark fashion",
  "emo":r"emo|scene|alternative|punk|band tee",
  "y2k":r"y2k|2000s|2000|baby tee|low-rise|low rise",
  "old money":r"old money|quiet luxury|classic|tailored|knit polo",
  "skater":r"skater|skate|skateboard|baggy|streetwear",
  "techwear":r"techwear|utility|technical|functional|cargo",
  "balletcore":r"ballet|balletcore|wrap cardigan|tulle|dancewear",
  "indie sleaze":r"indie|sleaze|leather|rock fashion|vintage",
  "vintage denim":r"vintage|denim|jeans|jean jacket",
  "casual chic":r"casual chic|smart casual|tailored|blazer|trousers",
  "varsity":r"varsity|letterman|college|school jacket|team jacket",
  "boho":r"boho|bohemian|embroidered|maxi|flowing",
  "punk":r"punk|studded|leather|alternative|mohawk",
 }
 outfit_cues=re.compile(r"outfit|clothing|wearing|full body|full-length|dress|shirt|blouse|skirt|trousers|pants|jeans|jacket|sweater|cardigan|coat|suit|apparel|garment|jumper|hoodie|flannel|denim|shorts|polo|knitwear|uniform",re.I)
 relevance=re.compile(style_relevance.get(style,r"fashion"),re.I)
 checked=0
 rejected={"license":0,"blocked_or_style":0,"dimensions":0,"duplicate_or_missing":0}
 for page in candidates:
  info=(page.get("imageinfo") or [{}])[0]
  meta=info.get("extmetadata") or {}
  license_name=html.unescape((meta.get("LicenseShortName") or {}).get("value","")).strip()
  normalized=license_name.lower()
  # Permit attribution and share-alike licences, CC0, and public domain.
  # Explicitly reject non-commercial and no-derivatives variants.
  reusable=(normalized.startswith("cc by ") or normalized.startswith("cc by-sa") or
            normalized in ("cc0","public domain"))
  if not reusable or re.search(r"\\bNC\\b|\\bND\\b",license_name,re.I):
   rejected["license"]+=1
   continue
  title=page.get("title","")
  description=html.unescape(re.sub("<[^>]+>"," ",(meta.get("ImageDescription") or {}).get("value","")))
  searchable=title+" "+description
  # Search hits are noisy; require both outfit/clothing evidence and a style cue.
  if blocked.search(searchable) or not outfit_cues.search(searchable) or not relevance.search(searchable):
   rejected["blocked_or_style"]+=1
   continue
  mime=info.get("mime","")
  width=int(info.get("width") or 0); height=int(info.get("height") or 0)
  ratio=height/max(1,width)
  if mime not in ("image/jpeg","image/png","image/webp") or width<600 or height<700 or ratio<0.9 or ratio>2.6:
   rejected["dimensions"]+=1
   continue
  image_url=info.get("thumburl") or info.get("url")
  page_url=info.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/"+urllib.parse.quote(title.replace(" ","_")))
  if not image_url or image_url in USED_PHOTOS:
   rejected["duplicate_or_missing"]+=1
   continue
  checked+=1
  try:
   download=urllib.request.Request(image_url,headers=headers)
   with urllib.request.urlopen(download,timeout=30) as response:
    raw=response.read()
   photo=Image.open(BytesIO(raw)).convert("RGB")
   if photo.width<560 or photo.height<380: continue
   sample=photo.resize((96,96)).convert("L")
   if sample.getextrema()[1]-sample.getextrema()[0]<24: continue
   author=html.unescape(re.sub("<[^>]+>"," ",(meta.get("Artist") or {}).get("value","Unknown author"))).strip()
   USED_PHOTOS.add(image_url)
   PHOTO_CREDITS.append(f"{author} — {title}: {page_url} ({license_name})")
   log(f"[fashion] accepted Commons photo for {style}: {title} ({photo.width}x{photo.height}, {license_name})")
   return photo
  except Exception as e:
   log("[fashion] rejected Commons image:",title,type(e).__name__,str(e)[:100])
 log(f"[fashion] no suitable licensed photo for {style}; search_results={len(candidates)}; downloadable_candidates={checked}; rejected={rejected}")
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
 photo=real_outfit_photo(seed,style,top_name,bottom_name)
 if photo is None:
  raise RuntimeError("No suitable licensed real outfit photo found. No drawn fallback or duplicate will be used.")
 # Fit the full photograph so shoes and accessories remain visible.
 photo.thumbnail((510,330),Image.Resampling.LANCZOS)
 im=bg((540,405),*palette)
 d=ImageDraw.Draw(im,"RGBA")
 d.rounded_rectangle((7,7,533,398),24,fill=(255,255,255,185),outline=(255,255,255,240),width=3)
 x=(540-photo.width)//2; y=42+(330-photo.height)//2
 im.alpha_composite(photo.convert("RGBA"),(x,y))
 d=ImageDraw.Draw(im,"RGBA")
 draw_choice_label(d,style,15 if label_position=="top" else 365)
 return im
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
 desc += build_description(styles[0][0],styles[1][0],category_noun="outfits")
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
 styles=rng.sample(STYLES,ROUND_COUNT*2); pairs=[]
 log(f"[fashion] age={age}; building {ROUND_COUNT} quick rounds from unique, style-searched Commons photos")
 for i in range(ROUND_COUNT):
  s1,t1,b1=styles[i*2]; s2,t2,b2=styles[i*2+1]; pal=PALETTES[rng.randrange(len(PALETTES))]
  c=rng.sample(COLORS,4)
  top=card(seed+i,s1,t1,b1,c[0],c[1],pal,"top")
  bottom=card(seed+i+1,s2,t2,b2,c[2],c[3],pal,"bottom")
  pairs.append((top,bottom))
 video=render(seed,age,pairs)
 probe=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(video)]))
 duration=float(probe["format"]["duration"]); log(f"[fashion] rounds={len(pairs)}; unique_photos={len(USED_PHOTOS)}; duration={duration:.3f}s; photo_credits={len(PHOTO_CREDITS)}")
 if len(USED_PHOTOS)!=ROUND_COUNT*2: raise RuntimeError(f"Expected 24 unique outfit photos, got {len(USED_PHOTOS)}")
 if abs(duration-DURATION)>0.15: raise RuntimeError(f"Duration check failed: {duration:.3f}s")
 if os.getenv("FASHION_TEST_ONLY","false").lower() in ("1","true","yes"):
  log("[fashion] TEST-ONLY mode: render validated; upload skipped.")
  notify(f"🧪 JARVIS Fashion test render ready.\nAge category: {age}\nDuration: {duration:.1f}s. No upload was made.")
  return
 link=upload(video,age,[s[0] for s in styles])
 notify(f"💗 JARVIS Fashion Short uploaded privately for review!\nOpen YouTube Studio to add audio and approve it.\nAge category: {age}\nDuration: {duration:.1f}s\n{link}")
 log("[fashion] PRIVATE REVIEW UPLOAD SUCCESS",link)
if __name__=="__main__":
 try: main()
 except Exception as e:
  log("[fashion] FAILED",str(e)); notify("❌ JARVIS Fashion failed: "+str(e)[:600]); raise
