import sys, subprocess
def params(path, start=None):
    cmd=["ffmpeg","-v","error"]+(["-ss",str(start)] if start is not None else [])+["-i",path,"-c:v","copy","-bsf:v","h264_mp4toannexb","-frames:v","1","-an","-f","h264","-"]
    b=subprocess.run(cmd,capture_output=True).stdout
    out={}; i=0; starts=[]
    while True:
        j=b.find(b"\x00\x00\x01",i)
        if j<0: break
        starts.append(j+3); i=j+3
    for k,s in enumerate(starts):
        e=(starts[k+1]-3) if k+1<len(starts) else len(b)
        nal=b[s:e].rstrip(b"\x00"); t=nal[0]&0x1f
        if t in (7,8): out.setdefault(t,nal.hex())
    return out
if __name__ == "__main__":
  a=params(sys.argv[1]); print(sys.argv[1], "SPS", a.get(7)); print(" PPS", a.get(8))
if __name__ == "__main__" and len(sys.argv)>2:
    b=params(sys.argv[2]); print(sys.argv[2], "SPS", b.get(7)); print(" PPS", b.get(8))
    print("identiques" if a==b else "DIFFÉRENTS")
