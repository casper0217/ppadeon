"""Loopback-only transient web app. Only the in-memory client holds edits."""
import sys,os,time,secrets,threading,json,webbrowser,traceback,ctypes
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
ROOT=Path(__file__).resolve().parent
key='/'+secrets.token_urlsafe(21)+'/'
busy=threading.Lock()
touched=time.monotonic()
demos={f.name:f for f in sorted((ROOT/'demo'/'rack').glob('IMG_*.jpg'))}
def reply_json(d):return json.dumps(d,ensure_ascii=False).encode('utf8')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,b,mime='application/json',status=200):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(b)
    def request_path(self):
        global touched
        u=urlsplit(self.path)
        if self.headers.get('Host')!=host or not u.path.startswith(key) or self.headers.get('Origin',origin)!=origin:
            raise PermissionError()
        touched=time.monotonic()
        return u.path[len(key):],{k:v[0] for k,v in parse_qs(u.query).items()}
    def do_GET(self):
        try:
            path,_=self.request_path()
            files={'':('index.html','text/html;charset=utf-8'),'style.css':('style.css','text/css'),'editor.js':('editor.js','text/javascript;charset=utf-8'),'mark.ico':('mark.ico','image/x-icon'),
                   'work-order.html':('work-order.html','text/html;charset=utf-8'),'work-order.js':('work-order.js','text/javascript;charset=utf-8')}
            if path in files:
                name,mime=files[path]
                self.reply((ROOT/name).read_bytes(),mime)
            elif path=='ping':self.reply(reply_json({'samples':list(demos)}))
            elif path.startswith('demo/') and path[5:] in demos:self.reply(demos[path[5:]].read_bytes(),'image/jpeg')
            else:raise PermissionError()
        except (FileNotFoundError,PermissionError):self.reply(b'{}',status=404)
        except ConnectionError:pass
    def do_POST(self):
        global touched
        try:
            path,q=self.request_path()
            if self.headers.get('X-Editor')!='1':raise PermissionError()
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=64*1024*1024:raise ValueError('파일은 64 MB 이하로 선택해 주세요.')
            b=self.rfile.read(n)
            if path=='edit':
                with busy:
                    obj=engine.edit(b,min(1,max(0,float(q.get('s',.85)))),q.get('mode','auto'),min(.94,max(.62,float(q.get('fit',.89)))),q.get('neck')=='1',q.get('studio')=='1',q.get('pins','off'),q.get('edge','auto'),min(4800,int(q.get('large',0))),q.get('precision','C')=='C')
                self.reply(reply_json(obj))
            elif path=='sam':
                import local_ai
                with busy:pts=local_ai.select(b,int(q['x']),int(q['y']))
                self.reply(reply_json({'pts':pts}))
            elif path=='heal':
                k=int(q['n'])
                with busy:result=engine.heal(b[:k],b[k:])
                self.reply(result,'image/png')
            else:raise PermissionError()
        except PermissionError:self.reply(b'{}',status=403)
        except ConnectionError:pass
        except Exception as e:
            if sys.stderr:traceback.print_exc()
            msg=str(e) if isinstance(e,ValueError) and not str(e).isascii() else '처리할 수 없는 사진이에요. 다른 파일이나 전체 사진 모드로 시도해 주세요.'
            self.reply(reply_json({'error':msg}),status=400)
        finally:touched=time.monotonic()
if __name__=='__main__':
    try:
        import engine
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            host='127.0.0.1:'+str(server.server_port)
            origin='http://'+host
            url=origin+key
            if '--check' in sys.argv:print(url,flush=True)
            elif not webbrowser.open(url):os.startfile(url)
            touched=time.monotonic()
            server.timeout=2
            while busy.locked() or time.monotonic()-touched<86400:
                server.handle_request()
    except Exception as e:
        if sys.stderr:raise
        ctypes.windll.user32.MessageBoxW(0,'프로그램 폴더의 압축을 모두 풀어 주세요.\n'+str(e),'옷결',16)
