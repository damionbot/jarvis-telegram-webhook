#!/usr/bin/env python3
"""JARVIS Fashion This-or-That Shorts; procedural artwork keeps the workflow free."""
import json, os, pathlib, random, subprocess, time, urllib.parse, urllib.request, html, re
from PIL import Image, ImageDraw, ImageFont

W,H,FPS=576,1024,24
DURATION=39.1
WORK=pathlib.Path("fashion_work"); OUT=pathlib.Path("out")
TG=os.getenv("TELEGRAM_BOT_TOKEN","").strip(); CHAT=os.getenv("TELEGRAM_CHAT_ID","").strip()
YT_ID=os.getenv("YOUTUBE_CLIENT_ID","").strip(); YT_SECRET=os.getenv("YOUTUBE_CLIENT_SECRET","").strip(); YT_REFRESH=os.getenv("YOUTUBE_REFRESH_TOKEN","").strip()
PEXELS_API_KEY=os.getenv("PEXELS_API_KEY","").strip()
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
("soft academia","knit cardigan","pleated skirt"),("sporty pastel","zip hoodie","wide joggers"),
("coquette casual","pink blouse","denim midi skirt"),("streetwear","oversized sweatshirt","cargo trousers"),
("summer clean","linen shirt","tailored shorts"),("preppy","striped polo","straight trousers"),
("cozy layers","soft sweater","straight jeans"),("minimal chic","neutral blouse","wide-leg pants")]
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
PHOTO_CATALOG=[
 (3927390,"Castorly Stock","https://www.pexels.com/photo/flat-lay-of-casual-fashion-items-3927390/"),
 (8187058,"Karen Laårk Boshoff","https://www.pexels.com/photo/elements-of-an-outfit-8187058/"),
 (31871762,"Vero Lova","https://www.pexels.com/photo/elegant-flat-lay-of-womens-fashion-accessories-31871762/"),
 (34976479,"Thang Nguyen","https://www.pexels.com/photo/stylish-fall-outfit-flat-lay-with-boots-34976479/"),
 (18533674,"Tien Nguyen","https://www.pexels.com/photo/clothes-on-yellow-background-18533674/"),
 (1670770,"Mnz","https://www.pexels.com/photo/pair-of-white-shoes-beside-pants-shirt-and-watch-1670770/"),
 (13258257,"La Photography","https://www.pexels.com/photo/clothes-on-white-background-13258257/"),
 (3944693,"Castorly Stock","https://www.pexels.com/photo/blue-and-white-checkered-top-beside-denim-shoes-3944693/"),
 (5405644,"Taryn Elliott","https://www.pexels.com/photo/flat-lay-of-a-womans-clothes-and-accessories-5405644/"),
]
random.shuffle(PHOTO_CATALOG)
def real_outfit_photo(seed,style):
 # Prefer Pexels API search for the selected aesthetic; the API is free subject to its limits.
 if PEXELS_API_KEY:
  try:
   query=f"{style} complete outfit full body fashion shoes"
   endpoint="https://api.pexels.com/v1/search?"+urllib.parse.urlencode({"query":query,"orientation":"portrait","per_page":30})
   req=urllib.request.Request(endpoint,headers={"Authorization":PEXELS_API_KEY,"User-Agent":"JARVISFashion/1.0"})
   with urllib.request.urlopen(req,timeout=30) as response: results=json.loads(response.read().decode("utf-8")).get("photos",[])
   random.shuffle(results)
   for item in results:
    photo_id=str(item.get("id",""))
    if not photo_id or photo_id in USED_PHOTOS: continue
    src=item.get("src",{}); image_url=src.get("large2x") or src.get("large") or src.get("original")
    if not image_url: continue
    try:
     from io import BytesIO
     image_req=urllib.request.Request(image_url,headers={"User-Agent":"JARVISFashion/1.0"})
     raw=urllib.request.urlopen(image_req,timeout=35).read()
     photo=Image.open(BytesIO(raw)).convert("RGB")
     if photo.width<500 or photo.height<650 or photo.height/max(1,photo.width)<1.05: continue
     photographer=item.get("photographer") or "Unknown photographer"; page_url=item.get("url") or "https://www.pexels.com/"
     PHOTO_CREDITS.append(f"{photographer} — Pexels photo {photo_id}: {page_url} (Pexels Free License)")
     USED_PHOTOS.add(photo_id); log(f"[fashion] style-matched Pexels photo {photo_id} for {style}")
     return photo
    except Exception as e: log("[fashion] rejected Pexels result:",photo_id,str(e)[:100])
   log("[fashion] no suitable style-matched API result for",style)
  except Exception as e: log("[fashion] Pexels API search failed:",str(e)[:160])
 # Existing no-key catalogue fallback; configure PEXELS_API_KEY for semantic matching.
 while PHOTO_CATALOG:
 # Curated Pexels photos are published under the Pexels Free License.
 # Download original photographs; no drawn clothing fallback is permitted.
 while PHOTO_CATALOG:
  photo_id,photographer,page_url=PHOTO_CATALOG.pop()
  image_url=f"https://images.pexels.com/photos/{photo_id}/pexels-photo-{photo_id}.jpeg?auto=compress&cs=tinysrgb&w=1400"
  try:
   from io import BytesIO
   req=urllib.request.Request(image_url,headers={"User-Agent":"JARVISFashion/1.0"})
   raw=urllib.request.urlopen(req,timeout=35).read()
   photo=Image.open(BytesIO(raw)).convert("RGB")
   if photo.width<500 or photo.height<350: continue
   PHOTO_CREDITS.append(f"{photographer} — Pexels photo {photo_id}: {page_url} (Pexels Free License)")
   USED_PHOTOS.add(str(photo_id))
   log(f"[fashion] downloaded real outfit photo {photo_id} by {photographer}")
   return photo
  except Exception as e:
   log("[fashion] photo download failed:",photo_id,str(e)[:120])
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
 while size>12 and measure.textbbox((0,0),label,font=font(size,True))[2] > max_width: size-=1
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
 photo=real_outfit_photo(seed,style)
 if photo is None:
  raise RuntimeError("Could not find enough openly licensed real outfit photographs on Wikimedia Commons. No drawn fallback will be used.")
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
 WORK.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
 scenes=[intro(age,seed)]+[comparison(a,b,seed,i) for i,(a,b) in enumerate(pairs,1)]
 durations=[3.1,9.4,9.4,9.4,9.4]; clips=[]
 for i,(im,dur) in enumerate(zip(scenes,durations)):
  png=WORK/f"scene_{i}.png"; mp4=WORK/f"scene_{i}.mp4"; im.save(png)
  vf=f"scale=576:1024,fps={FPS},format=yuv420p"
  run(["ffmpeg","-y","-hide_banner","-loglevel","error","-loop","1","-i",str(png),"-t",str(dur),"-vf",vf,"-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-crf","22",str(mp4)])
  clips.append(mp4)
 ins=[]; filt=[]
 for p in clips: ins+=["-i",str(p)]
 filt.append("[0:v][1:v]xfade=transition=fade:duration=0.4:offset=2.70[v1]")
 offset=11.70
 for i in range(2,5):
  filt.append(f"[v{i-1}][{i}:v]xfade=transition=fade:duration=0.4:offset={offset:.2f}[v{i}]"); offset+=9.0
 out=OUT/"jarvis_fashion_this_or_that.mp4"
 run(["ffmpeg","-y","-hide_banner","-loglevel","error",*ins,"-filter_complex",";".join(filt),"-map","[v4]","-t",str(DURATION),"-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p","-movflags","+faststart",str(out)])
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
 styles=rng.sample(STYLES,8); pairs=[]
 for i in range(4):
  s1,t1,b1=styles[i*2]; s2,t2,b2=styles[i*2+1]; pal=PALETTES[rng.randrange(len(PALETTES))]
  c=rng.sample(COLORS,4)
  pairs.append((card(seed+i,s1,t1,b1,c[0],c[1],pal,"top"),card(seed+i+1,s2,t2,b2,c[2],c[3],pal,"bottom")))
 log(f"[fashion] age={age}; sourcing style-matched photos; Pexels API enabled={bool(PEXELS_API_KEY)}")
 video=render(seed,age,pairs)
 probe=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(video)]))
 duration=float(probe["format"]["duration"]); log(f"[fashion] duration={duration:.3f}s; real_photos={len(USED_PHOTOS)}; photo_credits={len(PHOTO_CREDITS)}")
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
