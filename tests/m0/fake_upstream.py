# runs inside AdGuard's network namespace: list server on 127.0.0.1:8080, fake upstream on 127.0.0.1:5399
import threading,socket,functools,http.server
h=functools.partial(http.server.SimpleHTTPRequestHandler,directory='/lists')
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1',8080),h).serve_forever,daemon=True).start()
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,1<<21); s.bind(('127.0.0.1',5399))
while True:
    q,a=s.recvfrom(1500)
    i=12
    while q[i]: i+=q[i]+1
    end=i+5; isA=q[i+1:i+3]==b'\0\1'
    r=q[:2]+b'\x81\x80\0\1'+(b'\0\1' if isA else b'\0\0')+b'\0\0\0\0'+q[12:end]
    if isA: r+=b'\xc0\x0c\0\1\0\1\0\0\x0e\x10\0\4'+bytes([203,0,113,9])
    s.sendto(r,a)
