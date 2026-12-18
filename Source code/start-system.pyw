import sys,subprocess,time,urllib.request,webbrowser
from pathlib import Path
root=Path(__file__).parent
url="http://127.0.0.1:8766/"
def online():
 try:
  return urllib.request.urlopen(url,timeout=2).status==200
 except Exception:return False
if not online():
 (root.parent/"app-data").mkdir(exist_ok=True)
 with open(root.parent/"app-data/server.log","a") as out,open(root.parent/"app-data/server-error.log","a") as err:
  subprocess.Popen([sys.executable,str(root/"mail-sync-server.py")],cwd=root,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
 for i in range(30):
  if online():break
  time.sleep(.5)
if online():webbrowser.open(url)
else:
 import ctypes
 ctypes.windll.user32.MessageBoxW(0,"后台启动失败，请查看 app-data/server-error.log。","客户系统",16)
