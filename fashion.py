#!/usr/bin/env python3
"""JARVIS Fashion This-or-That Shorts; procedural artwork keeps the workflow free."""
import json, os, pathlib, random, subprocess, time, urllib.parse, urllib.request
from PIL import Image, ImageDraw, ImageFont

W,H,FPS=576,1024,24
DURATION=39.1
WORK=pathlib.Path("fashion_work"); OUT=pathlib.Path("out")
TG=os.getenv("TELEGRAM_BOT_TOKEN","").strip(); CHAT=os.getenv("TELEGRAM_CHAT_ID","").strip()
YT_ID=os.getenv("YOUTUBE_CLIENT_ID","").strip(); YT_SECRET=os.getenv("YOUTUBE_CLIENT_SECRET","").strip(); YT_REFRESH=os.getenv("YOUTUBE_REFRESH_TOKEN","").strip()
BRAND=os.getenv("FASHION_BRAND","JARVIS FASHION").strip()[:28]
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
def card(seed,style,top_name,bottom_name,c1,c2,palette):
 im=bg((W,430),*palette); d=ImageDraw.Draw(im,"RGBA")
 d.rounded_rectangle((8,8,568,422),25,fill=(255,255,255,135),outline=(255,255,255,220),width=2)
 # one complete coordinated flat-lay outfit per card
 cx=280; y=90
 d.polygon([(cx-52,y+15),(cx-23,y),(cx,y+17),(cx+23,y),(cx+52,y+15),(cx+65,y+68),(cx+42,y+78),(cx+34,y+145),(cx-34,y+145),(cx-42,y+78),(cx-65,y+68)],fill=c1,outline="#766879")
 d.polygon([(cx-36,238),(cx+36,238),(cx+58,360),(cx+8,360),(cx,300),(cx-8,360),(cx-58,360)],fill=c2,outline="#766879")
 # folds and collar
 d.line((cx,110,cx,225),fill="#fff4fa",width=3); d.polygon([(cx-23,91),(cx,118),(cx+23,91),(cx,132)],fill="#fff8fc",outline="#958397")
 # sneakers
 for x in (72,132):
  d.ellipse((x-18,350,x+28,375),fill="#fff",outline="#8b8290",width=2); d.line((x-8,357,x+15,357),fill=c1,width=3)
 # handbag + handle
 d.rounded_rectangle((425,190,520,280),18,fill=c1,outline="#fff",width=3); d.arc((440,155,505,228),180,360,fill="#fff8fc",width=5)
 # hat
 d.pieslice((424,45,520,125),180,360,fill=c2,outline="#786b80",width=2); d.arc((430,78,514,140),180,350,fill="#786b80",width=3)
 # glasses and jewellery
 d.ellipse((65,100,105,140),outline="#766879",width=4); d.ellipse((109,100,149,140),outline="#766879",width=4); d.line((104,120,110,120),fill="#766879",width=4)
 d.arc((68,265,145,335),195,345,fill="#fff",width=4); d.ellipse((102,296,112,306),fill="#e8c56d")
 d.rounded_rectangle((20,18,214,56),15,fill=(255,255,255,185))
 d.text((31,28),style.upper(),font=font(15,True),fill="#55465e")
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
  vf=f"scale=576:1024,zoompan=z='min(1.04,1+0.0003*on)':d={int(dur*FPS)}:s=576x1024:fps={FPS},format=yuv420p"
  run(["ffmpeg","-y","-hide_banner","-loglevel","error","-loop","1","-i",str(png),"-t",str(dur),"-vf",vf,"-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-crf","22",str(mp4)])
  clips.append(mp4)
 ins=[]; filt=[]
 for p in clips: ins+=["-i",str(p)]
 filt.append("[0:v][1:v]xfade=transition=fade:duration=0.4:offset=2.70[v1]")
 offset=12.10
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
 desc=f"Which outfit are you choosing? Comment TOP or BOTTOM 💗\n\nStyles: {', '.join(styles)}\n\n#Shorts #ThisOrThat #OutfitIdeas #Fashion"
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
  pairs.append((card(seed+i,s1,t1,b1,c[0],c[1],pal),card(seed+i+1,s2,t2,b2,c[2],c[3],pal)))
 log(f"[fashion] age={age}; eight coordinated outfit concepts")
 video=render(seed,age,pairs)
 probe=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(video)]))
 duration=float(probe["format"]["duration"]); log(f"[fashion] duration={duration:.3f}s")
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
